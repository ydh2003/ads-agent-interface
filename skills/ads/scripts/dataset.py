"""Select finite numeric ADS vectors and compare two datasets without dumping text."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def fingerprint(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


def load(path, block, columns, expected_hash=None):
    import numpy as np
    from keysight.ads import dataset
    before = fingerprint(path)
    if expected_hash and expected_hash != before:
        raise ValueError('dataset digest mismatch')
    with dataset.open(path,mode='r') as ds:
        if not block:
            return {'vectorsets':list(ds.varblock_names),'sha256':before}
        frame = ds[block].to_dataframe()
    if fingerprint(path) != before:
        raise ValueError('dataset changed')
    if not columns:
        return {'sha256':before,'columns':list(frame.columns),'axes':list(frame.index.names),'points':len(frame)}
    if not len(frame) or frame.index.nlevels != 1 or not frame.index.is_unique:
        raise ValueError('select one nonempty, unique sweep')
    x = frame.index.to_numpy(dtype=float)
    y = frame[columns].to_numpy(dtype=complex)
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('nonfinite data')
    result = {'sha256':before,'vectorset':block,'axis':frame.index.name,'x':x.tolist(),
              'values_ri':{c:np.column_stack((v.real,v.imag)).tolist() for c,v in zip(columns,y.T)}}
    for prefix in ('PortName[','PortZ['):
        for col in frame.columns:
            if col.startswith(prefix):
                result.setdefault('ports',{})[col] = [str(v) for v in frame[col]]
    return result


def compare(data, baseline):
    import numpy as np
    for key in ('vectorset','axis','x','ports'):
        if data.get(key) != baseline.get(key):
            raise ValueError('incompatible '+key)
    stats = {}
    for col, values in data['values_ri'].items():
        delta = np.asarray(values) - np.asarray(baseline['values_ri'][col])
        mag = np.hypot(delta[:,0],delta[:,1])
        stats[col] = dict(max_abs=float(mag.max()),worst_x=data['x'][int(mag.argmax())],
                          rms=float(np.sqrt(np.mean(mag**2))))
    return stats



def numeric_grid(frame, columns):
    """Keep the complete independent tuple; never flatten, reorder or fill missing cells."""
    import numpy as np
    axes = list(frame.index.names)
    if (not len(frame) or not frame.index.is_unique or not columns or not axes
            or not all(isinstance(k, str) and k for k in axes)
            or len(set(axes)) != len(axes) or len(set(columns)) != len(columns)
            or not frame.columns.is_unique or set(axes).intersection(columns)):
        raise ValueError('expected unique named axes, points and selected vectors')
    coords = []
    for axis in axes:
        raw = frame.index.get_level_values(axis).to_numpy()
        if raw.dtype.kind not in 'iuf' or not np.isfinite(raw).all():
            raise ValueError('expected finite real axis: ' + axis)
        coords.append(raw.tolist())
    values = {}
    for name in columns:
        raw = frame[name].to_numpy()
        if raw.dtype.kind not in 'iufc' or not np.isfinite(raw).all():
            raise ValueError('expected finite numeric vector: ' + name)
        values[name] = np.column_stack((raw.real, raw.imag)).tolist()
    return dict(axes=axes, coordinates=[list(t) for t in zip(*coords)], values_ri=values)


def load_grid(path, block, columns, expected_hash=None):
    from keysight.ads import dataset
    before = fingerprint(path)
    if expected_hash and before != expected_hash:
        raise ValueError('dataset digest mismatch')
    with dataset.open(path, mode='r') as ds:
        result = numeric_grid(ds[block].to_dataframe(), columns)
    if fingerprint(path) != before:
        raise ValueError('dataset changed during read')
    result.update(sha256=before, vectorset=block)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path)
    p.add_argument('--sha256')
    p.add_argument('--block')
    p.add_argument('--vector',action='append')
    p.add_argument('--baseline',type=Path)
    p.add_argument('--output',type=Path)
    p.add_argument('--grid',action='store_true',help='retain all named numeric axes and tuples')
    args=p.parse_args()
    if args.grid and (args.baseline or not args.vector or not args.block):
        p.error('--grid requires --block and --vector; compare by explicit coordinates')
    if (args.baseline and not args.vector) or (args.vector and not args.block):
        p.error('comparison requires --block and --vector')
    data=(load_grid if args.grid else load)(args.dataset,args.block,args.vector,args.sha256)
    if args.baseline:
        baseline=load(args.baseline,args.block,args.vector)
        data.update(baseline_sha256=baseline['sha256'],differences=compare(data,baseline))
    text=json.dumps(data,allow_nan=False)
    if args.output:
        with args.output.open('x',encoding='utf-8') as stream:
            stream.write(text+'\n')
    else:
        print(text)


if __name__=='__main__':
    try:
        main()
    except (ImportError,KeyError,ValueError,OSError) as exc:
        sys.exit('ADS dataset: '+str(exc))
