"""Analyze independently collected pilot records; no live inference."""
import argparse
import json
import random
from pathlib import Path
from .records import load_clusters
from .selection import Config, select


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('records',type=Path)
    ap.add_argument('--workflow',required=True,choices=['support','engineering','analytics'])
    ap.add_argument('--config',type=Path,required=True,help='JSON fields of selection.Config')
    ap.add_argument('--budget',type=float,required=True)
    ap.add_argument('--seed',type=int,default=20261011)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    rows=[json.loads(line) for line in args.records.read_text().splitlines() if line.strip()]
    streams=load_clusters(rows,args.workflow,split='pilot',evidence='benchmark')
    cfg=Config(**json.loads(args.config.read_text()))
    order=list(range(len(streams['p0'])))
    random.Random(args.seed).shuffle(order)
    streams={p:[block[i] for i in order] for p,block in streams.items()}
    outputs={method:select(streams,cfg,args.budget,method) for method in ['point','uniform','adaptive','ltt']}
    args.out.write_text(json.dumps({'evidence':'imported_benchmark_records','workflow':args.workflow,
                                   'seed':args.seed,'results':outputs},indent=2)+'\n')


if __name__=='__main__': main()
