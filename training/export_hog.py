"""Export a locally generated research SVC as non-pickle NumPy arrays."""
import argparse,json,sys
from pathlib import Path
import numpy as np
import joblib
p=argparse.ArgumentParser()
p.add_argument('trusted_checkpoint')
p.add_argument('features_cache')
p.add_argument('output')
args=p.parse_args()
p=Path(args.output);p.mkdir(parents=True,exist_ok=True)
# Never point this exporter at third-party or downloaded pickle files.
m=joblib.load(args.trusted_checkpoint)
with np.load(args.features_cache,allow_pickle=False) as f:
 x=f['test_x']
 expected=m.predict(x)
 labels=f['labels']
if not np.array_equal(m.classes_,labels):raise ValueError("Class label order differs")
def compare(dtype):
 sv=m.support_vectors_.astype(dtype).astype(np.float32)
 norm=(sv*sv).sum(1)
 cut=np.r_[0,m.n_support_.cumsum()]
 dual=m.dual_coef_.astype(np.float32)
 intercept=m.intercept_.astype(np.float32)
 votes=[]
 for take in np.array_split(x,max(1,len(x)//24)):
  xx=take.astype(np.float32)
  diff=(xx*xx).sum(1)[:,None]+norm[None,:]-2*(xx@sv.T)
  ker=np.exp(np.maximum(diff,0)*np.float32(-m._gamma))
  v=np.zeros((len(xx),len(labels)),dtype=np.int16)
  pair=0
  for i in range(len(labels)-1):
   sl=slice(cut[i],cut[i+1])
   for j in range(i+1,len(labels)):
    sr=slice(cut[j],cut[j+1])
    score=(ker[:,sl]@dual[j-1,sl])+(ker[:,sr]@dual[i,sr])+intercept[pair]
    positive=score>0
    v[:,i]+=positive;v[:,j]+=~positive
    pair+=1
  votes.extend(np.argmax(v,axis=1))
 predicted=labels[np.asarray(votes)]
 return int((predicted!=expected).sum())
dtypes=[np.float16]
first=compare(dtypes[0])
if first: dtypes.append(np.float32)
mismatches={str(np.dtype(dtypes[0])):first}
if len(dtypes)>1:mismatches['float32']=compare(dtypes[1])
winner=min(dtypes,key=lambda dt:(mismatches[str(np.dtype(dt))],np.dtype(dt).itemsize))
artifact=p/'medname_hog_svm.npz'
np.savez_compressed(artifact,support_vectors=m.support_vectors_.astype(winner),
                    n_support=m.n_support_.astype(np.int32),dual_coef=m.dual_coef_.astype(np.float32),
                    intercept=m.intercept_.astype(np.float32),gamma=np.array(m._gamma,dtype=np.float64),
                    labels=labels.astype('U'),classes=m.classes_.astype('U'))
with np.load(artifact,allow_pickle=False) as f:
 assert f['support_vectors'].shape==m.support_vectors_.shape and len(f['labels'])==78
receipt={"export":"data-only NumPy arrays","filename":artifact.name,"media_basename_only":True,
         "dtype":str(np.dtype(winner)),"bytes":artifact.stat().st_size,"n_heldout_predictions_compared":len(expected),
         "prediction_mismatch_count":mismatches[str(np.dtype(winner))],"precision_qa":mismatches,
         "scope":"Numerical parity check against same sklearn classifier; no model tuning."}
(p/'export_qa.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt,indent=2),flush=True)
