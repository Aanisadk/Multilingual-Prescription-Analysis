"""Train a quick non-neural HOG-SVM benchmark; evaluation remains cropped words only."""
import argparse, json
from pathlib import Path
import numpy as np
from train import fetch_data

def extract_hog(x):
    pix=x[0]
    gy,gx=np.gradient(pix)
    mag=np.hypot(gx,gy)
    a=(np.arctan2(gy,gx)%np.pi)*(9/np.pi)
    grids=[]
    for cell in (8,16):
        hy,wx=pix.shape
        q=np.arange(9,dtype=np.float32)
        delta=np.abs((a[:,:,None]-q+4.5)%9-4.5)
        votes=np.maximum(1-delta,0)*mag[:,:,None]
        h=votes.reshape(hy//cell,cell,wx//cell,cell,9).sum((1,3))
        b=np.concatenate([h[:-1,:-1],h[:-1,1:],h[1:,:-1],h[1:,1:]],axis=-1)
        b/=np.sqrt((b*b).sum(-1,keepdims=True)+1e-3)
        b=b.clip(0,.22)
        b/=np.sqrt((b*b).sum(-1,keepdims=True)+1e-3)
        grids.append(b.ravel()/np.sqrt((b*b).sum()+1e-3))
    return np.concatenate(grids)

def main():
    from sklearn.svm import SVC
    from sklearn.metrics import f1_score
    p=argparse.ArgumentParser();p.add_argument('--cache',default='.benchmark_cache')
    p.add_argument('--output',default='results_baseline');a=p.parse_args()
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    datasets,labels,counts,files=fetch_data(Path(a.cache))
    feat={s:(np.stack([extract_hog(xx) for xx in x]),y) for s,(x,y) in datasets.items()}
    rows=[]; best=None;best_model=None
    for c,g in ((2,.5),(8,1),(12,2),(20,3)):
        m=SVC(kernel='rbf',C=c,gamma=g,cache_size=1900)
        m.fit(*feat['train'])
        va=float(m.score(*feat['validation']))
        rows.append({'C':c,'gamma':g,'val_accuracy':va})
        print('HOG-SVM',c,g,va,flush=True)
        if best is None or va>best['val_accuracy']:
            best=rows[-1];best_model=m
    x,y=feat['test'];t=best_model.predict(x)
    metrics=dict(model='Multiscale HOG + RBF SVM',val_accuracy=best['val_accuracy'],
                 test_accuracy=float((t==np.asarray(y)).mean()),test_macro_f1=float(f1_score(y,t,average='macro',zero_division=0)),
                 validation_search=rows,split_counts=counts,classes=len(labels),target_met=best['val_accuracy']>=.9,
                 scope='Closed-set single Latin-script medicine-name crops only',benchmark_source_files=files)
    (out/'baseline_metrics.json').write_text(json.dumps(metrics,indent=2))
    print('BASELINE',json.dumps(metrics),flush=True)
if __name__=='__main__': main()
