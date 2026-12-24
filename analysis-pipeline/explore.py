"""Wide numeric tables and optional adjusted linear analysis, without forced grouping."""
import csv, hashlib, json, math, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from source import read_table,write_json


def write_rows(path,rows):
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def matrix(df,cols,method):
    if method not in ('pearson','spearman'):
        raise ValueError('Specify pearson or spearman')
    cells=[]
    for i,a in enumerate(cols):
        for j,b in enumerate(cols[:i+1]):
            data=df[[a,b]].dropna()
            x,y=data.to_numpy(dtype=float).T
            r=None
            reason=""
            if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:
                reason="constant or fewer than three pairs"
            else:
                if method=="spearman":
                    x,y=stats.rankdata(x),stats.rankdata(y)
                xc,yc=x-x.mean(),y-y.mean()
                r=float(np.clip((xc @ yc)/(np.linalg.norm(xc)*np.linalg.norm(yc)),-1,1))
                if not math.isclose(r,float(np.corrcoef(x,y)[0,1]),abs_tol=1e-10):
                    raise ValueError(f"Check numerical precision in {a} and {b}")
            cells.append(dict(left=a,right=b,n=len(data),omitted=len(df)-len(data),method=method,r=r,
                              reason=reason,i=i,j=j))
    return cells


def fit(df,cfg,out):
    """OLS on the common sample. Center and scale for fitting, report original units."""
    cols=cfg["predictors"]
    yname=cfg["value"]
    if (not isinstance(cols,list) or not cols or len(set(cols))!=len(cols) or
            yname in cols or not set(cols+[yname])<=set(cfg['numeric'])):
        raise ValueError("List distinct numeric predictors and a separate numeric outcome")
    data=df[cols+[yname]].dropna()
    n,p=len(data),len(cols)+1
    if n<=p or data.nunique().min()<2:
        raise ValueError("Constant term or insufficient complete rows. Change the model explicitly.")
    x,y=data[cols].to_numpy(float),data[yname].to_numpy(float)
    mean,sd=x.mean(axis=0),x.std(axis=0)
    z=np.column_stack((np.ones(n),(x-mean)/sd))
    beta,_,rank,sing=np.linalg.lstsq(z,y,rcond=None)
    if rank!=p:
        raise ValueError("Predictors are linearly dependent. Review definitions before fitting.")
    convert=np.eye(p)
    convert[0,1:]=-mean/sd
    convert[1:,1:]=np.diag(1/sd)
    coef=convert @ beta
    fitted=z @ beta
    residual=y-fitted
    if not np.allclose(coef[0]+x @ coef[1:],fitted,atol=1e-9,rtol=1e-9):
        raise ValueError("Predictions change on conversion to original units")
    q,r=np.linalg.qr(z,mode="reduced")
    hat=np.square(q).sum(axis=1)
    if not math.isclose(hat.sum(),p,abs_tol=1e-8):
        raise ValueError("Leverage sum differs from model rank")
    rss=float(residual @ residual)
    total=float((y-y.mean()) @ (y-y.mean()))
    df_resid=n-p
    model=dict(outcome=yname,predictors=cols,n=n,excluded=len(df)-n,rank=p,
               scaled_condition_number=float(sing[0]/sing[-1]),residual_df=df_resid,
               r2=1-rss/total,adjusted_r2=1-(rss/df_resid)/(total/(n-1)),rmse=math.sqrt(rss/n),
               rmse_scope="in sample",coefficients=[dict(term=k,estimate=float(b)) for k,b in zip(["(Intercept)"]+cols,coef)])
    # A high leverage row can make HC3 and deleted-residual diagnostics undefined.
    infer=cfg.get('design')=="independent"
    stable=hat.max()<1-1e-9 and rss>1e-20*total and model["scaled_condition_number"]<1e8
    if stable:
        deleted=residual/(1-hat)
        model['leave_one_out_rmse']=float(np.sqrt(np.mean(deleted**2)))
        if infer:
            level=cfg.get("confidence",.95)
            if not 0<level<1:
                raise ValueError("Check confidence")
            transform=convert @ np.linalg.solve(r,q.T)
            sandwich=(transform*deleted) @ (transform*deleted).T
            se=np.sqrt(np.diag(sandwich))
            half=stats.t.ppf((1+level)/2,df_resid)*se
            for row,b,s,h in zip(model['coefficients'],coef,se,half):
                row.update(hc3_se=float(s),low=float(b-h),high=float(b+h))
            model.update(confidence=level,method="HC3 heteroscedasticity-robust SE, approximate pointwise t intervals")
    if 'method' not in model:
        model['interval_note']=("Descriptive model, independence not asserted" if not infer else
                                 "Near-exact fit, high leverage or poor conditioning. Inspect design manually.")
    write_rows(out/"coefficients.csv",model['coefficients'])
    write_rows(out/"residuals.csv",[dict(record=int(k)+1,observed=a,fitted=b,residual=c,leverage=d,
                deleted_residual=deleted[j] if stable else None) for j,(k,a,b,c,d) in
                enumerate(zip(data.index,y,fitted,residual,hat))])
    return model


def heatmap(cfg,cells,out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import findfont
    from matplotlib.ft2font import FT2Font
    cols=cfg['numeric']
    labels=[str(cfg.get('labels',{}).get(c,c)) for c in cols]
    n=len(cols)
    if not 2<=n<=16 or len(set(labels))!=n:
        raise ValueError("Use 2–16 distinct, short labels per matrix")
    font=cfg.get("font","DejaVu Sans")
    glyphs=FT2Font(findfont(font,fallback_to_default=False)).get_charmap()
    if any(ord(s) not in glyphs for s in ''.join(labels) if not s.isspace()):
        raise ValueError("Choose a font covering every matrix label")
    vals=np.full((n,n),np.nan)
    for c in cells:
        if c["r"] is not None:
            vals[c['i'],c['j']]=c["r"]
    with plt.rc_context({'font.family':font,'pdf.fonttype':42,'svg.fonttype':'none'}):
        f,ax=plt.subplots(figsize=(max(5.1,n*.79+2),max(4.4,n*.69+1.9)),layout="constrained")
        try:
            img=ax.imshow(vals,vmin=-1,vmax=1,cmap='RdBu_r',interpolation='nearest')
            f.colorbar(img,ax=ax,ticks=[-1,-.5,0,.5,1],shrink=.75)
            ax.set_xticks(range(n),labels,rotation=34,ha="right",rotation_mode="anchor",fontsize=9)
            ax.set_yticks(range(n),labels,fontsize=9)
            ax.set_title(cells[0]["method"].title()+" correlation",loc="left",fontsize=13,pad=12)
            ax.tick_params(length=0,pad=6)
            for k in ax.spines.values():
                k.set_visible(False)
            for c in cells:
                r=c["r"]
                label="NA" if r is None else ("0.00" if abs(r)<.005 else f"{r:.2f}")
                ax.text(c["j"],c["i"],label+f"\nn={c['n']}",ha="center",va="center",
                        color=("white" if r is not None and abs(r)>.59 else "#152639"),fontsize=8)
            f.canvas.draw()
            for group in [ax.get_xticklabels(),ax.get_yticklabels()]:
                boxes=[t.get_window_extent(f.canvas.get_renderer()) for t in group]
                if any(a.overlaps(b) for a,b in zip(boxes,boxes[1:])):
                    raise ValueError("Matrix labels overlap. Provide a shorter labels map with a field key.")
            for ext in ('png','svg','pdf'):
                f.savefig(out/("matrix."+ext),dpi=cfg.get("dpi",300),facecolor="white")
        finally:
            plt.close(f)


def run(cfg,out):
    cols=cfg["numeric"]
    if not isinstance(cols,list) or len(cols)<2 or len(cols)!=len(set(cols)):
        raise ValueError("Choose at least two distinct numeric columns")
    if cfg.get("design","describe") not in ("independent","describe"):
        raise ValueError("Use a paired or clustered method for repeated measurements")
    out.mkdir(parents=True,exist_ok=True)
    df,info=read_table(cfg)
    if cfg.get("unit_id") and cfg.get("design")=="independent":
        ids=df[cfg['unit_id']].astype("string").str.strip()
        if ids.isna().any() or ids.eq("").any() or ids.duplicated().any():
            raise ValueError("Resolve missing or repeated unit IDs before assuming independence")
    write_json(out/"import.json",info)
    rows=[]
    for k in cols:
        s=df[k].dropna()
        value=lambda x:float(x) if pd.notna(x) else None
        a,b,c=s.quantile([.25,.5,.75])
        rows.append(dict(field=k,label=cfg.get('labels',{}).get(k,k),unit=cfg.get("units",{}).get(k,""),
                      n=len(s),missing=len(df)-len(s),distinct=s.nunique(),minimum=value(s.min()),
                      q1=value(a),median=value(b),q3=value(c),maximum=value(s.max()),mean=value(s.mean()),sd=value(s.std())))
    write_rows(out/"profile.csv",rows)
    work=df[cols].copy()
    work.insert(0,'source_record',np.arange(1,len(work)+1))
    work.to_csv(out/"observations.csv",index=False)
    cells=matrix(df,cols,cfg.get("association_method","pearson"))
    write_rows(out/"correlations.csv",cells)
    if cfg.get('matrix_plot',False):
        heatmap(cfg,cells,out)
    report=dict(source=info["source"],records=len(df),method=cells[0]["method"],matrix="pairwise complete descriptive associations",
                sample_scope="available rows per column and pair; one common complete sample for optional OLS")
    lines=["# Numeric analysis","",f"{info['source']} · {len(df)} records. Values and row numbers are in observations.csv.",
           "",f"{report['method'].title()} coefficients use complete pairs. Each cell reports its own n. "
           "NA means fewer than three pairs or a constant. Pooled associations can reflect group structure."]
    if cfg.get('matrix_plot'):
        lines+=["","![Coefficients and sample sizes](matrix.png)"]
    if cfg.get("predictors"):
        model=fit(df,cfg,out)
        report["linear_model"]=model
        lines+=["","## Linear model for "+str(model["outcome"]),"",
                f"Complete rows {model['n']}, excluded {model['excluded']}. R² {model['r2']:.5g}. "
                f"In-sample RMSE {model['rmse']:.5g}.",model.get("method",model.get("interval_note")),
                "","Each slope is the estimated change in the outcome per one original predictor unit holding the "
                "other included predictors fixed. This is an association. Inspect leverage and residual structure."]
        for c in model['coefficients']:
            ci=f", pointwise interval [{c['low']:.5g}, {c['high']:.5g}]" if 'low' in c else ""
            lines.append(f"- {c['term']} {c['estimate']:.5g}"+ci)
    write_json(out/"analysis.json",report)
    (out/"analysis.md").write_text("\n".join(lines)+"\n",encoding='utf-8')
    # Check exact record pairs on disk, including ties and nulls. No row order guessing.
    reread=pd.read_csv(out/"observations.csv",float_precision="round_trip")
    with (out/"correlations.csv").open(encoding="utf-8",newline="") as stream:
        verify=list(csv.DictReader(stream))
    if len(verify)!=len(cells) or not np.array_equal(reread[cols].to_numpy(float),df[cols].to_numpy(float),equal_nan=True):
        raise ValueError("Recheck saved numerical observations")
    for c in verify:
        pair=reread[[c["left"],c["right"]]].dropna()
        if len(pair)!=int(c["n"]):
            raise ValueError("Pair counts differ after saving")
        if c["r"]:
            x,y=pair.to_numpy(float).T
            r=stats.spearmanr(x,y).statistic if c['method']=="spearman" else stats.pearsonr(x,y).statistic
            if not math.isclose(r,float(c["r"]),abs_tol=1e-9):
                raise ValueError("Saved association differs from recomputation")
    print("Rechecked",len(cells),"matrix cells on",len(df),"rows")


if __name__=="__main__":
    config,dest=map(Path,sys.argv[1:])
    run(json.loads(config.read_text(encoding='utf-8-sig')),dest)

