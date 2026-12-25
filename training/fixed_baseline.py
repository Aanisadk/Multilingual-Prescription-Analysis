"""Reproduce the validation-selected compact classical baseline after a cloud restart."""
import argparse,json,hashlib,time
from pathlib import Path
import numpy as np
from sklearn.svm import SVC
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support, balanced_accuracy_score, f1_score
from train import fetch_data
from baseline import extract_hog

p=argparse.ArgumentParser()
p.add_argument('--cache',default='.benchmark_cache')
p.add_argument('--output',default='results_baseline')
p.add_argument('--features-cache',default=None)
a=p.parse_args(); out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
cache=Path(a.cache)
grab=lambda file:hashlib.sha256(file.read_bytes()).hexdigest()
data_id=hashlib.sha256((''.join(grab(f) for f in sorted(cache.glob('*.parquet')))+grab(Path(__file__).with_name('medname_runtime.py'))+grab(Path(__file__).with_name('baseline.py'))).encode()).hexdigest()
fp=Path(a.features_cache) if a.features_cache else None
if fp and fp.exists():
 with np.load(fp,allow_pickle=False) as q:
  if q['fingerprint'].item()==data_id:
   feat={k:(q[k+'_x'],q[k+'_y']) for k in ('train','validation','test')}
   labels=q['labels'].tolist();counts=json.loads(q['counts'].item());files=json.loads(q['files'].item())
  else:feat=None
else:feat=None
if feat is None:
 ds,labels,counts,files=fetch_data(cache)
 print('Verified data; extracting HOG',counts,flush=True)
 feat={}
 for k,(x,y) in ds.items():
  feat[k]=(np.stack([extract_hog(xx) for xx in x]),np.asarray(y))
  print('Prepared',k,len(y),flush=True)
 if fp:
  opts={k+'_x':v[0] for k,v in feat.items()}|{k+'_y':v[1] for k,v in feat.items()}
  tmp=fp.with_name(fp.name+'.tmp')
  with tmp.open('wb') as f:
   np.savez(f,**opts,fingerprint=data_id,labels=np.asarray(labels),counts=json.dumps(counts),files=json.dumps(files))
  tmp.replace(fp)
m=SVC(kernel='rbf',C=2,gamma=.5,cache_size=1000)
print('Fitting fixed HOG-SVM C=2, gamma=0.5; not tuning on test',flush=True)
start=time.monotonic()
m.fit(*feat['train'])
print('Fit seconds',time.monotonic()-start,flush=True)
x,y=feat['validation']; valpred=m.predict(x)
v=float(np.mean(valpred==y))
print('Validation checked',v,'(',int((valpred==y).sum()),'/',len(y),')',flush=True)
x,y=feat['test'];t=m.predict(x)
print('Heldout checked',float(np.mean(t==y)),flush=True)
prev=json.loads(Path(__file__).with_name('evidence').joinpath('validation_in_progress.json').read_text())['rows']
rows=[{'C':r['C'],'gamma':r['gamma'],'val_accuracy':r['validation_accuracy']} for r in prev]
# Model selection was already fixed on validation before test recovery.
metrics=dict(model='Multiscale HOG + RBF SVM',parameters={'C':2,'gamma':.5},
             val_accuracy=v,val_correct=int((valpred==feat['validation'][1]).sum()),validation_n=len(valpred),
             test_accuracy=float(np.mean(t==y)),test_correct=int((t==y).sum()),test_n=len(y),
             test_macro_f1=float(f1_score(y,t,average='macro',zero_division=0)),
             test_balanced_accuracy=float(balanced_accuracy_score(y,t)),validation_search=rows,
             split_counts=counts,classes=len(labels),target_met=v>=.90,
             scope='Closed-set single Latin-script medicine-name crops only',benchmark_source_files=files,
             fit_seconds=float(time.monotonic()-start),
             limitation='Three tried presets were logged before cloud restart; best validation tie broken by lower C and gamma. Benchmark is not established writer-disjoint; no full-page, multilingual OCR or clinical evaluation.')
(out/'baseline_metrics.json').write_text(json.dumps(metrics,indent=2))
print(json.dumps({k:v for k,v in metrics.items() if k!='benchmark_source_files'},indent=2),flush=True)
pr,re,fs,n=precision_recall_fscore_support(y,t,labels=labels,zero_division=0)
import csv
with (out/'per_class.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['label','precision','recall','f1','support']);w.writerows(zip(labels,pr,re,fs,n))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt,seaborn as sns
sns.set_theme(style='whitegrid')
cm=confusion_matrix(y,t,labels=labels)
fig,ax=plt.subplots(figsize=(14,13));sns.heatmap(cm,cmap='crest',square=True,xticklabels=labels,yticklabels=labels,ax=ax,cbar_kws={'shrink':.75})
ax.set(xlabel='Predicted class',ylabel='Reference class',title='Held-out test confusion matrix: HOG–SVM, single word crops')
ax.tick_params(labelsize=6);fig.tight_layout();fig.savefig(out/'confusion_matrix.png',dpi=160);plt.close(fig)
ids=np.argsort(fs);k=np.r_[ids[:10],ids[-10:]]
fig,ax=plt.subplots(figsize=(9,7));ax.barh([labels[i] for i in k],100*fs[k],color=['#ae6d66']*10+['#2c818e']*10)
ax.set(xlabel='Test F1 score (%)',xlim=(0,105),title='Lowest and highest class F1 scores (full table accompanies chart)')
fig.tight_layout();fig.savefig(out/'per_class.png',dpi=180);plt.close(fig)
# Store trusted local binary checkpoint only if small enough to ship. No download, no untrusted pickle.
import joblib
checkpoint=out/'research_hog_svc.joblib.tmp'
joblib.dump(m,checkpoint,compress=5)
if checkpoint.stat().st_size<=18_000_000:
 restored=joblib.load(checkpoint)
 if not np.array_equal(restored.predict(x[:12]),t[:12]):raise ValueError('Model round trip verification failed')
 checkpoint.replace(out/'research_hog_svc.joblib')
else:
 checkpoint.unlink()
 print('Compressed SVC too large for the handoff limit; training source and validated scores are retained.',flush=True)
