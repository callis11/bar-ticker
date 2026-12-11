"""Read a TensorFlow checkpoint (model.index + model.data-00000-of-00001) with plain Python and numpy: no TensorFlow.
The index is a LevelDB-style table of {variable name: where its numbers sit in the data file}."""
import struct

import numpy as np


def _varint(b, i):
    x = s = 0
    while True:
        c = b[i]
        i += 1
        x |= (c & 0x7F) << s
        if c < 0x80:
            return x, i
        s += 7


def _block(buf, off, size):
    if buf[off + size] != 0:                                  # 1 = snappy; TensorFlow writes these uncompressed
        raise ValueError("compressed checkpoint index")
    blk = buf[off:off + size]
    n = struct.unpack("<I", blk[-4:])[0]
    end = len(blk) - 4 - 4 * n
    i, key, out = 0, b"", []
    while i < end:
        shared, i = _varint(blk, i)
        non, i = _varint(blk, i)
        vlen, i = _varint(blk, i)
        key = key[:shared] + blk[i:i + non]
        i += non
        out.append((key, blk[i:i + vlen]))
        i += vlen
    return out


def _fields(b):
    """A protobuf message -> {field number: [values]} (varints as ints, the rest as bytes)."""
    i, out = 0, {}
    while i < len(b):
        tag, i = _varint(b, i)
        f, wt = tag >> 3, tag & 7
        if wt == 0:
            v, i = _varint(b, i)
        elif wt == 1:
            v, i = b[i:i + 8], i + 8
        elif wt == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif wt == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError("unknown protobuf wire type")
        out.setdefault(f, []).append(v)
    return out


def read_checkpoint(prefix):
    """{variable name: float32 array} for every float32 variable in the checkpoint at `prefix` (".../model")."""
    with open(prefix + ".index", "rb") as f:
        idx = f.read()
    if struct.unpack("<Q", idx[-8:])[0] != 0xDB4775248B80FB57:
        raise ValueError("not a TensorFlow checkpoint index")
    foot = idx[-48:]
    _, i = _varint(foot, 0)
    _, i = _varint(foot, i)                                   # the meta-index block: not needed
    ioff, i = _varint(foot, i)
    isize, i = _varint(foot, i)
    where = {}
    for _, handle in _block(idx, ioff, isize):
        off, j = _varint(handle, 0)
        size, j = _varint(handle, j)
        for key, val in _block(idx, off, size):
            if not key:
                continue                                      # the header entry
            e = _fields(val)
            if e.get(1, [0])[0] != 1 or 7 in e:               # float32 only, no sliced variables
                continue
            dims = []
            for sh in e.get(2, []):
                for d in _fields(sh).get(2, []):
                    dims.append(_fields(d).get(1, [0])[0])
            where[key.decode()] = (e.get(3, [0])[0], e.get(4, [0])[0], e.get(5, [0])[0], dims)
    out = {}
    with open(prefix + ".data-00000-of-00001", "rb") as f:
        for name, (shard, off, size, dims) in where.items():
            if shard != 0:
                raise ValueError("checkpoint in several pieces")
            f.seek(off)
            a = np.frombuffer(f.read(size), dtype="<f4")
            if a.size != int(np.prod(dims)) if dims else a.size != 1:
                raise ValueError("bad size for " + name)
            out[name] = a.reshape(dims)
    return out


if __name__ == "__main__":
    import sys
    v = read_checkpoint(sys.argv[1])
    for k in sorted(v):
        print(k, v[k].shape, float(np.abs(v[k]).mean()))
    print(len(v), "variables", sum(x.size for x in v.values()), "numbers")
