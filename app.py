import json, pandas as pd, streamlit as st, plotly.express as px, plotly.graph_objects as go, plotly.io as pio
st.set_page_config('Midnight Margin Lens', page_icon='🌙', layout='wide')
P='data/processed/'
AMBER,TEAL,RED,INK,CARD,LINE='#E8871E','#0F8B6C','#C8385A','#231B2E','#FFFFFF','#E4DDEB'
pio.templates['owl']=go.layout.Template(layout=dict(paper_bgcolor=CARD,plot_bgcolor=CARD,colorway=[AMBER,TEAL,RED,'#6C4AB6'],
    font=dict(family='DM Sans, sans-serif',color=INK),margin=dict(l=48,r=24,t=56,b=40),
    xaxis=dict(gridcolor=LINE,zerolinecolor=LINE),yaxis=dict(gridcolor=LINE,zerolinecolor=LINE),legend=dict(orientation='h',y=1.12,x=1,xanchor='right')))
pio.templates.default='owl'
st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@600;800&family=DM+Sans:wght@400;600&display=swap');
.stApp{{background:#F7F4FA;color:{INK};font-family:DM Sans,sans-serif}}
h1,h2,h3{{font-family:Outfit,sans-serif!important}} header[data-testid=stHeader]{{background:transparent}}
section[data-testid=stSidebar]{{background:#EFE9F5;border-right:1px solid {LINE}}}
.hero{{border:1px solid {LINE};border-top:6px solid #6C4AB6;border-radius:18px;padding:22px 28px;background:{CARD};margin-bottom:18px}}
.hero h2{{margin:0;padding:0;font-size:clamp(1.4rem,2.6vw,2.2rem)}} .hero p{{margin:8px 0 0;color:#5C5270}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin-bottom:18px}}
.kpi{{background:{CARD};border:1px solid {LINE};border-radius:14px;padding:16px 18px}}
.kpi span{{color:#6E6482;font-size:.9rem}} .kpi b{{display:block;font:800 1.7rem Outfit,sans-serif;margin-top:4px}}
[data-testid=stPlotlyChart]{{border:1px solid {LINE};border-radius:14px;overflow:hidden}}
</style>""",unsafe_allow_html=True)
@st.cache_data
def load():
    o=pd.read_parquet(P+'orders.parquet')
    o['band']=pd.cut(o.hour,[-1,3,11,17,23],labels=['00-04 night','04-12','12-18','18-24']).astype(str)
    return o
o=load(); f=o
st.sidebar.title('🌙 Margin Lens')
page=st.radio('Page',['Executive overview','Night vs day','Unit economics','Retention','Experiment','Data quality'],horizontal=True,label_visibility='collapsed')
with st.sidebar.expander('Filters',expanded=True):
    for col,label in [('city','City'),('week','Week'),('band','Hour band'),('experiment_group','Experiment group')]:
        s=st.multiselect(label,sorted(o[col].unique()),format_func=lambda x:str(x)[:10])
        if s: f=f[f[col].isin(s)]
    a,b=o.date.min().date(),o.date.max().date()
    r=st.date_input('Date range',(a,b),a,b)
    if len(r)==2: f=f[f.date.between(pd.Timestamp(r[0]),pd.Timestamp(r[1]))]
st.title(page)
if f.empty: st.info('No orders match. Clear a filter.'); st.stop()
f=f.assign(period=f.night.map({True:'night',False:'day'}),cm=f.order_margin-f.store_alloc)
def money(v):
    s='-' if v<0 else ''; v=abs(v)
    return f'{s}₹{v/1e7:.2f} Cr' if v>=1e7 else f'{s}₹{v/1e5:.2f} L' if v>=1e5 else f'{s}₹{v:,.0f}'
def cards(items):
    st.markdown('<div class="grid">'+''.join(f'<div class="kpi"><span>{l}</span><b style="color:{c}">{v}</b></div>' for l,v,c in items)+'</div>',unsafe_allow_html=True)
def hero(title,text):
    st.markdown(f'<div class="hero"><h2>{title}</h2><p>{text}</p></div>',unsafe_allow_html=True)
def chart(fig): st.plotly_chart(fig,width='stretch',theme=None)
def table(d): st.dataframe(d,width='stretch',hide_index=True)
def summary(by):
    g=f.groupby(by).agg(orders=('order_id','size'),gmv=('gmv','sum'),net_revenue=('net_revenue','sum'),aov=('gmv','mean'),order_margin=('order_margin','sum'),store_cost=('store_alloc','sum'),margin=('cm','sum'),refunds=('refund','sum'))
    g['margin_per_order']=g.margin/g.orders; return g.reset_index()
def show(by,y='margin_per_order'):
    g=summary(by); name=y.replace('_',' ')
    fig=px.bar(g,x=by,y=y,title=f'{name.capitalize()} by {by}',labels={y:name},text_auto='.3s')
    if y=='margin_per_order': fig.update_traces(marker_color=[RED if v<0 else TEAL for v in g[y]])
    chart(fig)
    with st.expander(f'Detailed table by {by}'): table(g.round(2))
def waterfall(x,title):
    v=[n for _,n in x]
    chart(go.Figure(go.Waterfall(x=[n for n,_ in x]+['Result'],y=v+[0],measure=['relative']*len(x)+['total'],
        text=[money(n) for n in v+[sum(v)]],textposition='outside',cliponaxis=False,connector=dict(line=dict(color=LINE)),
        increasing=dict(marker=dict(color=TEAL)),decreasing=dict(marker=dict(color=RED)),totals=dict(marker=dict(color=AMBER)))).update_layout(title=title,showlegend=False))
if page=='Executive overview':
    post=f[f.post]; night=post[post.night]
    if len(night):
        m=night.cm.mean(); word='lose' if m<0 else 'earn'
        hero(f'Night orders {word} <span style="color:{RED if m<0 else TEAL}">₹{abs(m):.2f}</span> each',
             f'Since launch, after night store cost, for the current filters. Before store cost the figure is ₹{night.order_margin.mean():.2f} per order.')
    n=f.groupby('customer_id').size(); total=f.cm.sum()
    cards([('Total orders',f'{len(f):,}',INK),('GMV',money(f.gmv.sum()),INK),('Net revenue',money(f.net_revenue.sum()),INK),('Average order value',f'₹{f.gmv.mean():.0f}',INK),
        ('Contribution margin',money(total),RED if total<0 else TEAL),('Margin per order',f'₹{f.cm.mean():.1f}',RED if f.cm.mean()<0 else TEAL),
        ('Repeat rate',f'{(n>1).mean():.1%}',INK),('On-time delivery',f'{(f.delivered_minutes<=f.promised_minutes).mean():.1%}',INK)])
    if len(post):
        h=post.groupby('hour').cm.mean()
        chart(go.Figure(go.Barpolar(r=h.abs(),theta=[x*15+7.5 for x in h.index],width=14,marker_color=[RED if v<0 else (AMBER if i<4 else TEAL) for i,v in h.items()],
            customdata=list(zip(h.index,h.round(2))),hovertemplate='%{customdata[0]}:00<br>₹%{customdata[1]} per order<extra></extra>')).update_layout(
            title='The 24-hour margin clock since launch (red means loss)',height=460,
            polar=dict(bgcolor=CARD,angularaxis=dict(direction='clockwise',rotation=90,tickvals=list(range(0,360,45)),ticktext=[f'{x:02d}:00' for x in range(0,24,3)],gridcolor=LINE),radialaxis=dict(gridcolor=LINE))))
    show('week','gmv'); show('city')
elif page=='Night vs day':
    g=f.assign(on=f.delivered_minutes<=f.promised_minutes).groupby('period').agg(aov=('gmv','mean'),on=('on','mean'),m=('cm','mean'))
    for p,x in g.iterrows():
        st.subheader(p.capitalize())
        cards([('Average order value',f'₹{x.aov:.0f}',INK),('On-time delivery',f'{x.on:.1%}',INK),('Margin per order',f'₹{x.m:.2f}',RED if x.m<0 else TEAL)])
    show('period'); show('hour','orders')
elif page=='Unit economics':
    st.caption('Order margin excludes store cost. Margin includes night store cost, shared over each store-night’s orders. Filtered views carry only the share of the selected orders.')
    for tab,(p,g) in zip(st.tabs([p.capitalize() for p in sorted(f.period.unique())]),f.groupby('period')):
        with tab:
            l,r=st.columns([2,3])
            with l: waterfall([('GMV',g.gmv.sum()),('Discounts',-g.discount.sum())],'GMV less discounts')
            with r: waterfall([('Margin + fees',g.net_revenue.sum()),('Rider',-g.rider_cost_per_order.sum()),('Packaging',-g.packaging.sum()),('Night store',-g.store_alloc.sum())],'Revenue to contribution margin')
    show('city'); show('band')
elif page=='Retention':
    n=f[f.night].groupby('customer_id').size()
    cards([('Night customers',f'{len(n):,}',INK),('Night repeat rate',f'{(n>1).mean():.1%}' if len(n) else 'No night orders',AMBER)])
    if len(n):
        chart(px.histogram(x=n,title='Night orders per night customer',labels={'x':'night orders'}))
        st.subheader('Top 100 night customers'); table(n.sort_values(ascending=False).head(100).rename('night orders').reset_index())
elif page=='Experiment':
    e=pd.read_csv(P+'experiment.csv'); w=e[e.metric.str.startswith('week_')]
    x=e.set_index('metric')
    hero('Free delivery added orders but reduced margin','All assigned users since launch (intention-to-treat). Sidebar filters do not apply.')
    cards([('Night orders per user',f"{x.loc['night_orders','diff']/x.loc['night_orders','control']:+.1%}",TEAL),('Margin per assigned user',f"₹{x.loc['margin_allocated','diff']:.2f}",RED),('Night conversion p-value',f"{x.loc['night_conversion','p_value']:.2f}",AMBER)])
    fig=go.Figure(go.Scatter(x=w.metric.str[5:],y=w['diff'],mode='lines+markers',line=dict(color=AMBER,width=3),error_y=dict(type='data',array=w.ci_high-w['diff'],color=TEAL)))
    fig.add_hline(y=0,line_dash='dot',line_color=RED); chart(fig.update_layout(title='Weekly lift in night orders per user (95% interval)',xaxis_title='week starting (month-day)',xaxis_type='category'))
    d=pd.read_csv(P+'forecast.csv')
    fig=go.Figure([go.Scatter(x=d.date,y=d.high,line_width=0,showlegend=False),go.Scatter(x=d.date,y=d.low,fill='tonexty',fillcolor='rgba(15,139,108,.18)',line_width=0,name='95% interval'),go.Scatter(x=d.date,y=d.forecast,line=dict(color=AMBER,width=3),name='forecast')])
    chart(fig.update_layout(title='Four-week night demand forecast'))
    st.caption('Linear trend plus weekday, fitted on 8 weeks that include launch and novelty effects. Treat as indicative.')
    with st.expander('All experiment metrics'): table(e.round(4))
else:
    q=json.load(open(P+'quality.json'))
    cards([(k,f'{v:,}',AMBER if k=='Final delivered orders' else INK) for k,v in q.items()])