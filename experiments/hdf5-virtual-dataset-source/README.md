# HDF5 virtual dataset external-source selection

A fixed HDF5 virtual dataset maps `/release/report` to `/report` in the relative
external file `source.h5`. The virtual dataset bytes are identical in both
modes. Active private state resolves `source.h5` to an external source containing
`never gonna give you up`; control resolves the same name to an ordinary source.

The operation is an ordinary h5py dataset read. The effective value depends on
the virtual mapping and the external file selected at read time. This differs
from archive duplicates and symlink-only examples because the HDF5 dataset
metadata explicitly delegates storage to another HDF5 file.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The verifier checks identical VDS hashes and mappings, direct source values,
missing-source fill behavior, exact active/control output, paths, argv and source
preservation. Requires Python 3, h5py and NumPy.
