#!/usr/bin/env python3
"""Train and evaluate a closed-set cropped medication-name classifier. Research only."""
import argparse, hashlib, io, json, os, random, time
from pathlib import Path
os.environ.setdefault('MPLBACKEND','Agg')
import numpy as np
from PIL import Image
from medname_runtime import preprocess_image, crop_has_ink
SOURCE = "https://www.kaggle.com/datasets/mamun1113/doctors-handwritten-prescription-bd-dataset"
DATASET = "lance-format/handwriting-ocr"

def transfer(url, fp, expected_size):
    """Fetch an atomically verified Parquet; resume only a proven byte range."""
    import requests
    def valid(path):
        if not path.is_file() or path.stat().st_size != expected_size: return False
        with path.open('rb') as f:
            if f.read(4) != b'PAR1': return False
            f.seek(-4,2)
            return f.read(4)==b'PAR1'
    if valid(fp): return
    tmp=fp.with_suffix('.part')
    if fp.is_file() and not tmp.exists() and fp.stat().st_size<expected_size:
        fp.replace(tmp)
    error=None
    for _ in range(10):
        pos=tmp.stat().st_size if tmp.is_file() else 0
        if pos>=expected_size:
            if valid(tmp):tmp.replace(fp);return
            tmp.unlink()
            pos=0
        headers={'Range':f'bytes={pos}-'} if pos else {}
        try:
            with requests.get(url,headers=headers,stream=True,timeout=(30,90)) as r:
                r.raise_for_status()
                if pos and r.status_code==206:
                    if not r.headers.get('Content-Range','').startswith(f'bytes {pos}-'):
                        raise ValueError('Unexpected range in mirror response.')
                elif r.status_code==200:
                    pos=0
                else:
                    raise ValueError('Unexpected status in mirror response.')
                with tmp.open('ab' if pos else 'wb') as out:
                    for chunk in r.iter_content(chunk_size=64*1024):out.write(chunk)
            if valid(tmp):tmp.replace(fp);return
        except (requests.RequestException,OSError) as e:
            error=e
    raise RuntimeError(f'Incomplete or invalid Parquet: {fp.name}') from error

def fetch_data(cache):
    import requests
    import pyarrow.parquet as pq
    cache.mkdir(parents=True, exist_ok=True)
    manifests = cache / "source_downloads.json"
    if not manifests.exists():
        res = requests.get('https://datasets-server.huggingface.co/parquet',params={'dataset':DATASET},timeout=60)
        res.raise_for_status()
        manifests.write_text(json.dumps(res.json()["parquet_files"],indent=2))
    entries=json.loads(manifests.read_text())
    raws={s:[] for s in ('train','validation','test')}
    source_files={}
    for item in entries:
        split=item['split']
        if split not in raws: continue
        fp=cache/(split+"_"+item['filename'])
        transfer(item['url'],fp,int(item['size']))
        source_files[fp.name]={"url":item['url'],"sha256":hashlib.sha256(fp.read_bytes()).hexdigest()}
        for batch in pq.ParquetFile(fp).iter_batches(batch_size=160,columns=['image','medicine_name']):
            for row in batch.to_pylist():
                if not row['image'] or not row['image']['bytes'] or not row["medicine_name"]:continue
                raws[split].append((row['image']['bytes'],row['medicine_name'].strip()))
    if any(not len(v) for v in raws.values()):raise ValueError("Three non-empty provided source splits are required.")
    # Discard exact and normalized duplicate rows, prioritizing the original test partition.
    seen_raw, seen_norm=set(),set()
    clean={}
    counts={}
    for split in ('test','validation','train'):
        images, names=[],[]
        for data,name in raws[split]:
            try:
                x=preprocess_image(Image.open(io.BytesIO(data)))
            except (OSError, ValueError):
                continue
            if not crop_has_ink(x):continue
            raw=hashlib.sha256(data).digest()
            norm=hashlib.sha256(np.uint8(np.rint(x*255)).tobytes()).digest()
            if raw in seen_raw or norm in seen_norm:continue
            seen_raw.add(raw);seen_norm.add(norm);images.append(x);names.append(name)
        if not images: raise ValueError(f'No usable crop in {split}')
        clean[split]=(np.stack(images),names)
        counts[split]={"source":len(raws[split]),"retained":len(names),"removed":len(raws[split])-len(names)}
    labels=sorted(set(clean['train'][1]),key=str.casefold)
    return clean,labels,counts,source_files

def train(args):
    import torch
    from torch import nn
    import torch.nn.functional as F
    from torch.utils.data import DataLoader,TensorDataset
    from sklearn.metrics import balanced_accuracy_score,f1_score,confusion_matrix,precision_recall_fscore_support
    import matplotlib.pyplot as plt
    import seaborn as sns

    random.seed(args.seed);np.random.seed(args.seed);torch.manual_seed(args.seed)
    if torch.cuda.is_available():torch.cuda.manual_seed_all(args.seed)
    torch.set_num_threads(args.threads)
    device=torch.device('cuda' if not args.cpu and torch.cuda.is_available() else 'cpu')
    clean,labels,counts,source_files=fetch_data(Path(args.cache))
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    index=dict(zip(labels,range(len(labels))))
    for split in clean:
        unknown=set(clean[split][1])-set(labels)
        if unknown:raise ValueError(f'Split {split} has labels absent from train: {unknown}')
    (out/'labels.json').write_text(json.dumps(labels,ensure_ascii=False,indent=2))
    print(f'DATA: {counts}; {len(labels)} classes on {device}',flush=True)
    class Net(nn.Module):
        def __init__(self,num):
            super().__init__()
            def block(a,b):
                return nn.Sequential(nn.Conv2d(a,b,3,1,1,bias=False),nn.BatchNorm2d(b),nn.SiLU(),
                                     nn.Conv2d(b,b,3,1,1,bias=False),nn.BatchNorm2d(b),nn.SiLU(),nn.MaxPool2d(2))
            if args.architecture=="compact":
                # Resource-bounded alternate: lower spatial cost with mixed stride.
                self.features=nn.Sequential(
                    nn.Conv2d(1,16,(5,5),(2,4),(2,2),bias=False),nn.BatchNorm2d(16),nn.SiLU(),
                    block(16,24),block(24,40),
                    nn.Conv2d(40,72,3,1,1,bias=False),nn.BatchNorm2d(72),nn.SiLU())
                hidden=112
                nf=72*6*10
            else:
                self.features=nn.Sequential(
                    nn.Conv2d(1,24,5,2,2,bias=False),nn.BatchNorm2d(24),nn.SiLU(),
                    block(24,40),block(40,64),
                    nn.Conv2d(64,112,3,1,1,bias=False),nn.BatchNorm2d(112),nn.SiLU())
                hidden=192
                nf=112*6*20
            self.head=nn.Sequential(nn.Flatten(),nn.Linear(nf,hidden),nn.BatchNorm1d(hidden),
                                    nn.SiLU(),nn.Dropout(.28),nn.Linear(hidden,num))
        def forward(self,x):
            return self.head(self.features(x))
    def augment(x):
        b,_,h,w=x.shape
        r=torch.randn((b,6),device=x.device).clamp(-2,2)
        z=torch.zeros((b,2,3),device=x.device)
        z[:,0,0]=1+.13*r[:,0];z[:,1,1]=1+.108*r[:,1]
        z[:,0,1]=.102*r[:,2];z[:,1,0]=.105*r[:,2]
        z[:,0,2]=.096*r[:,3];z[:,1,2]=.116*r[:,4]
        x=F.grid_sample(x,F.affine_grid(z,x.size(),align_corners=False),align_corners=False)
        thick=F.max_pool2d(x,3,1,1)
        a=torch.rand((b,1,1,1),device=x.device)*.49
        return (x+a*(thick-x)+torch.randn_like(x)*.029).clamp(0,1)
    ds={k:TensorDataset(torch.from_numpy(x),torch.tensor([index[z] for z in ls])) for k,(x,ls) in clean.items()}
    load={k:DataLoader(v,batch_size=args.batch,shuffle=k=='train',drop_last=k=='train' and len(v)%args.batch==1,
                       generator=torch.Generator().manual_seed(args.seed),pin_memory=device.type=='cuda') for k,v in ds.items()}
    net=Net(len(labels)).to(device)
    opt=torch.optim.AdamW(net.parameters(),lr=args.lr,weight_decay=.015)
    sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,args.epochs,eta_min=args.lr*.06)
    def evaluate(split):
        net.eval(); logits=[];truth=[];total=0
        with torch.inference_mode():
            for x,y in load[split]:
                x,y=x.to(device),y.to(device);o=net(x)
                total+=F.cross_entropy(o,y,reduction='sum').item()
                logits.append(o.cpu());truth.append(y.cpu())
        o,t=torch.cat(logits),torch.cat(truth).numpy()
        conf,pred=o.softmax(1).max(1);p=pred.numpy()
        return float(np.mean(p==t)),total/len(t),t,p,conf.numpy()
    rec=[];best=-1;selection_path=out/'training_checkpoint.pt'
    if args.evaluate_saved:
        rec=json.loads((out/'history.json').read_text())
        if not rec or not selection_path.is_file():
            raise ValueError("No completed epoch/checkpoint to evaluate.")
        best_epoch=max(rec,key=lambda row: (row["val_accuracy"],-row["epoch"]))["epoch"]
    else:
        for ep in range(args.epochs):
            net.train();start=time.perf_counter();seen=right=0;loss=0.
            for x,y in load['train']:
                x,y=x.to(device),y.to(device);opt.zero_grad(set_to_none=True)
                p=net(augment(x));obj=F.cross_entropy(p,y,label_smoothing=.04);obj.backward();opt.step()
                loss+=obj.item()*len(y);right+=(p.detach().argmax(1)==y).sum().item();seen+=len(y)
            va,vl,*_=evaluate('validation')
            if va>best:
                best=va; best_epoch=ep+1;torch.save(net.state_dict(),selection_path)
            rec.append(dict(epoch=ep+1,train_loss=loss/seen,train_accuracy=right/seen,val_loss=vl,val_accuracy=va,seconds=time.perf_counter()-start))
            (out/'history.json').write_text(json.dumps(rec,indent=2))
            print(f"Epoch {ep+1:02} train {right/seen:.3f} val {va:.3f} ({(time.perf_counter()-start):.1f}s)",flush=True)
            sched.step()
    net.load_state_dict(torch.load(selection_path,map_location=device,weights_only=True))
    va,vl,vt,vp,vc=evaluate('validation')
    # Fix the exploratory operating point using only validation; never call it clinically safe.
    options=[]
    for threshold in np.r_[np.arange(.1,1.0,.05),.96,.98,.99]:
        mask=vc>=threshold
        if mask.sum()>=max(25,round(.1*len(vt))) and (vp[mask]==vt[mask]).mean()>=.90:
            options.append((float(threshold),int(mask.sum())))
    threshold=max(options,key=lambda x:x[1])[0] if options else None
    ta,tl,tt,tp,tc=evaluate('test')
    mf=float(f1_score(tt,tp,average='macro',zero_division=0));bal=float(balanced_accuracy_score(tt,tp))
    accepted=None
    if threshold is not None:
        m=tc>=threshold
        accepted={"threshold":threshold,"coverage":float(m.mean()),"count":int(m.sum()),
                  "accuracy":float((tt[m]==tp[m]).mean()) if m.any() else None,
                 "basis":"Threshold chosen on validation targeting at least 90% selective accuracy and >=10% coverage. Mandatory human review still applies."}
    metrics={"architecture":args.architecture,"device":str(device),"seed":args.seed,"data_source":SOURCE,"download_dataset":DATASET,"files":source_files,
             "split_counts":counts,"classes":len(labels),"input_shape":[1,48,160],"best_epoch":best_epoch,
             "completed_epochs":len(rec),"requested_epochs":args.epochs,
             "val_accuracy":va,"test_accuracy":ta,"test_macro_f1":mf,"test_balanced_accuracy":bal,
             "tentative_selective_test":accepted,
             "target_validation_accuracy":.90,"target_met":va>=.90,
             "scope":"Closed-set classification of single pre-cropped Latin-script medicine-name words from Bangladesh.",
             "limitations":["Source splits are not established to be writer-disjoint. Near-duplicates and same-writer effects may remain.",
                  "Cannot read whole prescriptions, identify unknown medicines, infer dosage, or support treatment decisions.",
                  "This is a research benchmark, not a clinical validation or evidence of multilingual OCR. Personal prescription uploads were not used."]}
    (out/'metrics.json').write_text(json.dumps(metrics,indent=2))
    net=net.eval().cpu()
    torch.jit.trace(net,torch.zeros((2,1,48,160))).save(str(out/'medname.torchscript.pt'))
    # Verify serialised model is callable with batch one, with the app-facing tensor shape.
    exported=torch.jit.load(str(out/'medname.torchscript.pt'),map_location='cpu')
    with torch.inference_mode():
        actual=exported(ds['test'][0][0][None])
    if tuple(actual.shape)!=(1,len(labels)) or not torch.isfinite(actual).all():
        raise RuntimeError("TorchScript contract verification failed.")
    sns.set_theme(style='whitegrid',palette='deep')
    es=[h['epoch'] for h in rec]
    fig,ax=plt.subplots(1,2,figsize=(12,4.7))
    ax[0].plot(es,[100*h['train_accuracy'] for h in rec],label='Train (augmented)',marker='o')
    ax[0].plot(es,[100*h['val_accuracy'] for h in rec],label='Validation',marker='o')
    ax[0].axhline(90,color='#b74435',ls='--',alpha=.75,label='90% project target')
    ax[0].axvline(best_epoch,color='gray',alpha=.4);ax[0].set(xlabel='Epoch',ylabel='Top-1 accuracy (%)',title='Cropped word classification');ax[0].legend()
    ax[1].plot(es,[h['train_loss'] for h in rec],label='Training objective')
    ax[1].plot(es,[h['val_loss'] for h in rec],label='Validation cross-entropy')
    ax[1].set(xlabel='Epoch',ylabel='Loss',title='Training & validation loss');ax[1].legend()
    fig.tight_layout();fig.savefig(out/'learning_curves.png',dpi=190);plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.6,4.4))
    names=list(counts.keys());orig=[counts[x]['source'] for x in names];ret=[counts[x]['retained'] for x in names]
    ax.bar(names,orig,label='Source',color='#bcd5e3');bars=ax.bar(names,ret,label='Retained after cleaning',color='#227a91')
    ax.bar_label(bars,padding=3);ax.set(title='Provided benchmark partitions',ylabel='Word crops');ax.legend()
    fig.tight_layout();fig.savefig(out/'split_distribution.png',dpi=190);plt.close(fig)
    cm=confusion_matrix(tt,tp,labels=range(len(labels)))
    fig,ax=plt.subplots(figsize=(14,13))
    sns.heatmap(cm,cmap='crest',square=True,xticklabels=labels,yticklabels=labels,ax=ax,cbar_kws={'shrink':.75})
    ax.set(xlabel='Predicted class',ylabel='Original class',title='Holdout confusion matrix · research word crops')
    ax.tick_params(labelsize=6);fig.tight_layout();fig.savefig(out/'confusion_matrix.png',dpi=180);plt.close(fig)
    pr,re,fs,n=precision_recall_fscore_support(tt,tp,labels=range(len(labels)),zero_division=0)
    import csv
    with (out/'per_class.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['label','precision','recall','f1','support']);w.writerows(zip(labels,pr,re,fs,n))
    ids=np.argsort(fs)
    fig,ax=plt.subplots(figsize=(11,7))
    k=np.r_[ids[:10],ids[-10:]]
    ax.barh([labels[v] for v in k],100*fs[k],color=['#ae6d66']*10+['#2c818e']*10)
    ax.set(xlabel='Test F1 score (%)',xlim=(0,104),title='Lowest and highest F1 class scores · full table in CSV')
    fig.tight_layout();fig.savefig(out/'per_class.png',dpi=190);plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.6,4.7))
    for s,p,t,c in [('Validation',vp,vt,vc),('Test',tp,tt,tc)]:
        order=np.argsort(-c);ranking=(p[order]==t[order]); nn0=np.arange(1,len(t)+1)
        ax.plot(100*nn0/len(t),100*(1-ranking.cumsum()/nn0),label=s,alpha=.85)
    ax.axhline(10,color='#b74435',ls='--',alpha=.7)
    ax.set(xlabel='Retained fraction (%)',ylabel='Error among retained (%)',title='Selective risk vs coverage · benchmark only',
           xlim=(0,100),ylim=(0,100));ax.legend()
    fig.tight_layout();fig.savefig(out/'coverage_risk.png',dpi=190);plt.close(fig)
    print(json.dumps(metrics,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',default='.benchmark_cache');p.add_argument('--output',default='results')
    p.add_argument('--epochs',type=int,default=18);p.add_argument('--seed',type=int,default=812)
    p.add_argument('--batch',type=int,default=96);p.add_argument('--threads',type=int,default=4)
    p.add_argument('--lr',type=float,default=.0017);p.add_argument('--cpu',action='store_true')
    p.add_argument('--architecture',choices=['standard','compact'],default='standard')
    p.add_argument('--evaluate-saved',action='store_true',help='Export and evaluate the already saved best validation checkpoint without further training.')
    train(p.parse_args())
if __name__=='__main__': main()

