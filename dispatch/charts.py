"""Offline Plotly views of synthetic coordinates and physical delivery paths."""
import plotly.graph_objects as go
import pandas as pd

GREEN, BLUE, ORANGE = "#007660","#325EB6","#CA591E"


def style(fig, height=350):
    fig.update_layout(height=height,margin=dict(l=12,r=16,t=15,b=12),
        font=dict(family="Arial",color="#345159",size=12),plot_bgcolor="#F2F6F4",
        paper_bgcolor="rgba(0,0,0,0)",legend=dict(orientation="h",y=-.1),
        hoverlabel=dict(bgcolor="white"),colorway=[GREEN,BLUE,ORANGE])
    return fig


def draw(g, legs=(), arrows=False):
    fig = go.Figure()
    pos = {n:d["pos"] for n,d in g.nodes(data=True)}
    x,y,mx,my,angles,tip = [],[],[],[],[],[]
    from math import atan2,degrees
    for a,b,e in g.edges(data=True):
        (u,v),(i,j) = pos[a],pos[b]
        x.extend([u,i,None])
        y.extend([v,j,None])
        mx.append(.3*u+.7*i)
        my.append(.3*v+.7*j)
        angles.append(degrees(atan2(i-u,j-v)))
        tip.append(f"{a} → {b} · {e['km']:.2f} km · {e['speed']} km/h")
    fig.add_trace(go.Scatter(x=x,y=y,mode="lines",line=dict(color="#CFDCD8",width=1.2),
                             hoverinfo="skip",showlegend=False))
    if arrows:
        fig.add_trace(go.Scatter(x=mx,y=my,mode="markers",text=tip,hoverinfo="text",
            marker=dict(symbol="triangle-up",angle=angles,size=8,color="#97ACA9"),name="Road"))
    for key,label,color,dash in [("outbound","Outbound",GREEN,"solid"),("return_path","Return",ORANGE,"dot")]:
        for idx,leg in enumerate(legs):
            points = [pos[n] for n in leg[key]]
            if not points:
                continue
            a,b = zip(*points)
            fig.add_trace(go.Scatter(x=a,y=b,mode="lines+markers",name=label,legendgroup=key,
                showlegend=idx==0,text=leg[key],hovertemplate=leg["vehicle"]+" · %{text}<extra></extra>",
                line=dict(width=3.5,color=color,dash=dash),
                marker=dict(symbol="arrow",angleref="previous",size=12,color=color,standoff=7)))
    for group,label,color,shape,size in [("junctions","Junction","#ABBFBB","circle",5),
            ("destinations","Destination",ORANGE,"circle",13),("warehouses","Warehouse",BLUE,"square",17)]:
        ids = [u for u in g if g.nodes[u]["kind"]==group]
        x,y = zip(*(pos[n] for n in ids))
        show = group!="junctions" and len(ids)<25
        fig.add_trace(go.Scatter(x=x,y=y,mode="markers+text" if show else "markers",
            text=ids,textposition="top center",name=label,
            customdata=[g.nodes[n]["label"] for n in ids],
            hovertemplate="%{customdata} · %{text}<br>%{x:.2f}, %{y:.2f} km<extra></extra>",
            marker=dict(size=size,color=color,symbol=shape,line=dict(width=1,color="white"))))
    fig.update_xaxes(showgrid=False,visible=False)
    fig.update_yaxes(showgrid=False,visible=False,scaleanchor="x",scaleratio=1)
    return style(fig,490)


def service_chart(balance):
    data = pd.DataFrame(balance).groupby("destination",sort=False)[["delivered","unmet"]].sum()
    fig = go.Figure()
    for col,name,c in [("delivered","Delivered",GREEN),("unmet","Unmet","#EBC8AD")]:
        fig.add_bar(y=data.index,x=data[col],orientation="h",name=name,marker_color=c)
    fig.update_layout(barmode="stack",xaxis_title="Saleable kg")
    return style(fig,max(310,min(900,32*len(data)+100)))


def comparison(df, metric, axis="method"):
    fig = go.Figure()
    for name,color in [("Greedy",BLUE),("MILP",GREEN)]:
        subset = df[df.method==name]
        fig.add_bar(x=subset[axis],y=subset[metric],name=name,marker_color=color,
                    texttemplate="%{y:,.2f}",textposition="auto")
    fig.update_layout(barmode="group",xaxis_type="category")
    return style(fig)
