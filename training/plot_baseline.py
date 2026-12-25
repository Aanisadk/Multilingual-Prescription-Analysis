import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
p=argparse.ArgumentParser()
p.add_argument('directory',default='results_baseline',nargs='?')
d=Path(p.parse_args().directory)
m=json.loads((d/'baseline_metrics.json').read_text())
sns.set_theme(style='whitegrid')
fig,ax=plt.subplots(1,2,figsize=(12,4.6))
vals=m.get('validation_search',[])
stages=[f"C={r['C']}\nγ={r['gamma']}" for r in vals]
colors=['#2B8796' if r['val_accuracy']==m['val_accuracy'] else '#B7D4DC' for r in vals]
b=ax[0].bar(stages,[100*r['val_accuracy'] for r in vals],color=colors)
ax[0].bar_label(b,fmt='%.1f%%',padding=4)
ax[0].axhline(90,color='#b25343',linestyle='--',linewidth=1.3,label='90% project target')
ax[0].set(ylim=(0,103),ylabel='Accuracy (%)',title='Validation parameter search only')
ax[0].legend(loc='lower right')
values=[m['val_accuracy'],m['test_accuracy'],m['test_macro_f1']]
b=ax[1].bar(['Validation\ntop-1','Test\ntop-1','Test\nmacro F1'],[v*100 for v in values],color=['#2B8796','#416D96','#604E84'])
ax[1].bar_label(b,fmt='%.1f%%',padding=4)
ax[1].set(ylim=(0,103),ylabel='Score (×100)',title='Selected HOG–SVM baseline')
fig.text(.5,.01,'Closed-set single cropped medicine-name words · not a whole-prescription or clinical validation',ha='center',color='#506578')
fig.tight_layout(rect=(0,.04,1,1))
fig.savefig(d/'baseline_validation_test.png',dpi=190)
