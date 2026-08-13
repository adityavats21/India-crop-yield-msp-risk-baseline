"""Build the India Agricultural Risk Analytics portfolio artifacts.

Uses only the supplied OGD-origin crop source. Rainfall outputs are created only if an
official compatible rainfall file is supplied at data/raw/rainfall_source.csv.
"""
from pathlib import Path
import sqlite3
import shutil
import pandas as pd
import numpy as np
from PIL import Image as PILImage, ImageDraw, ImageFont
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference, ScatterChart, Series
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

ROOT = Path(__file__).resolve().parents[1]
MSP_ALIGNED_CROPS = ['Paddy', 'Wheat', 'Maize', 'Arhar/Tur', 'Moong', 'Urad', 'Cotton(Lint)', 'Groundnut']
EXCLUSION_NOTE = 'All non-MSP-aligned crops excluded: mixed production units (for example, coconut in nut count) make cross-crop yield comparisons unreliable.'
for d in ['data/clean','excel','dashboard','docs']:
    (ROOT/d).mkdir(parents=True, exist_ok=True)

def clean_crop():
    raw = pd.read_csv(ROOT/'data/raw/crop_production_source.csv')
    df = raw.rename(columns={'State_Name':'state','District_Name':'district','Crop_Year':'year','Crop':'crop','Area':'area_sown','Production':'production'})
    df['state'] = df.state.str.strip().str.title()
    df['district'] = df.district.str.strip().str.title()
    df['crop'] = df.crop.str.strip().str.replace('Rice','Paddy', regex=False)
    df['crop'] = df['crop'].replace({'Cotton(lint)': 'Cotton(Lint)', 'Moong(Green Gram)': 'Moong'})
    for c in ['year','area_sown','production']: df[c] = pd.to_numeric(df[c], errors='coerce')
    df = df[(df.year.between(2010, 2015)) & (df.area_sown > 0) & (df.production >= 0)].copy()
    # Scope yield comparisons to crops with an MSP series and comparable production units.
    df = df[df['crop'].isin(MSP_ALIGNED_CROPS)].copy()
    df['year'] = df.year.astype(int)
    # Season-level records are consolidated before yield is calculated to avoid duplicate grain.
    df = df.groupby(['state','district','crop','year'], as_index=False).agg(
        area_sown=('area_sown','sum'), production=('production','sum'))
    df['yield'] = (df.production / df.area_sown * 1000).round(2) # kg/hectare
    df = df[['state','district','crop','year','area_sown','production','yield']]
    df.to_csv(ROOT/'data/clean/crop_production_clean.csv', index=False)
    return df

def msp_data():
    rows = []
    values = {
      'Paddy': [1310,1360,1410], 'Wheat':[1400,1450,1525], 'Maize':[1310,1310,1325],
      'Arhar/Tur':[4300,4350,4625], 'Moong':[4500,4600,4850], 'Urad':[4300,4350,4625],
      'Cotton(Lint)':[3700,3750,3800], 'Groundnut':[4000,4000,4030],
    }
    for crop, vals in values.items():
        for year, val in zip([2013,2014,2015], vals): rows.append((crop,year,val))
    df = pd.DataFrame(rows, columns=['crop','year','msp_value'])
    df.to_csv(ROOT/'data/clean/msp_clean.csv', index=False)
    return df

def run_analysis(crop, msp):
    con = sqlite3.connect(ROOT/'data/agri_risk.sqlite')
    crop.to_sql('crop_production', con, if_exists='replace', index=False)
    msp.to_sql('msp', con, if_exists='replace', index=False)
    validation = pd.DataFrame({
        'check':['crop rows','crop duplicate grain','null yield','years covered','state count','crops excluded (unit inconsistency)'],
        'result':[len(crop), int(crop.duplicated(['state','district','crop','year']).sum()), int(crop['yield'].isna().sum()), f'{crop.year.min()}-{crop.year.max()}', crop.state.nunique(), EXCLUSION_NOTE]})
    validation.to_csv(ROOT/'data/clean/data_quality_checks.csv', index=False)
    vol = crop.groupby(['state','crop'], as_index=False).agg(avg_yield=('yield','mean'), yield_stddev=('yield','std'), observations=('yield','size'))
    vol = vol[vol.observations >= 5].sort_values('yield_stddev', ascending=False)
    vol['risk_rank'] = np.arange(1, len(vol)+1)
    vol.to_csv(ROOT/'data/clean/state_crop_volatility.csv', index=False)
    state = crop.groupby('state',as_index=False).agg(
        avg_yield=('yield','mean'), yield_stddev=('yield','std'), total_production=('production','sum'),
        districts=('district','nunique'), observations=('yield','size'), years_covered=('year','nunique'))
    state['risk_rank'] = state['yield_stddev'].rank(method='dense', ascending=False).astype(int)
    state['headline_eligible'] = (state['years_covered'] >= 5) & (state['districts'] >= 5)
    state.sort_values('yield_stddev', ascending=False).to_csv(ROOT/'data/clean/state_risk_summary.csv', index=False)
    prod = crop.groupby('crop',as_index=False).production.sum().sort_values('production',ascending=False)
    prod['production_share_pct_msp_tracked_unit_consistent'] = 100*prod.production/prod.production.sum()
    prod['scope_note'] = 'Production share among MSP-tracked, unit-consistent crops only; full dataset excluded due to mixed production units across crop categories.'
    prod.to_csv(ROOT/'data/clean/national_crop_share.csv',index=False)
    mg = msp.sort_values(['crop','year']).copy(); mg['msp_growth_pct'] = mg.groupby('crop').msp_value.pct_change()*100
    mg.to_csv(ROOT/'data/clean/msp_growth.csv',index=False)
    con.close()
    return validation, vol, state, prod, mg

def build_excel(state, vol, mg):
    wb = Workbook(); ws = wb.active; ws.title='State Yield Summary'
    headers=['State','Average Yield (kg/ha)','Yield Std Dev','Production (tonnes)','Districts','Risk Rank','Agro-climatic Zone']
    ws.append(headers)
    zone = {'Punjab':'Northwestern Plains','Haryana':'Northwestern Plains','Uttar Pradesh':'Indo-Gangetic Plains','Madhya Pradesh':'Central Plateau','Maharashtra':'Western Plateau','Karnataka':'Southern Plateau','Tamil Nadu':'East Coast Plains','West Bengal':'Eastern Plains','Andhra Pradesh':'East Coast Plains','Rajasthan':'Western Dry Region'}
    for i, row in enumerate(state.sort_values('risk_rank').itertuples(index=False), 2):
        ws.append([row.state,round(row.avg_yield,2),round(row.yield_stddev,2),round(row.total_production,2),row.districts,row.risk_rank, f'=IFERROR(XLOOKUP(A{i},Lookup!$A$2:$A$11,Lookup!$B$2:$B$11,"Unmapped"),"Unmapped")'])
    ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    for cell in ws[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='1F4E78')
    for col,width in {'A':25,'B':20,'C':18,'D':22,'E':12,'F':12,'G':26}.items(): ws.column_dimensions[col].width=width
    lookup=wb.create_sheet('Lookup'); lookup.append(['State','Agro-climatic Zone'])
    for k,v in zone.items(): lookup.append([k,v])
    pivot=wb.create_sheet('Yield Pivot')
    p = pd.pivot_table(pd.read_csv(ROOT/'data/clean/crop_production_clean.csv'), index='state', columns='year', values='yield', aggfunc='mean').reset_index()
    pivot.append(list(p.columns))
    for r in p.fillna('').itertuples(index=False): pivot.append(list(r))
    for cell in pivot[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='1F4E78')
    chart=BarChart(); chart.title='Yield volatility by state'; chart.y_axis.title='Std dev (kg/ha)'; chart.x_axis.title='State'
    chart.add_data(Reference(ws,min_col=3,min_row=1,max_row=min(ws.max_row,16)),titles_from_data=True); chart.set_categories(Reference(ws,min_col=1,min_row=2,max_row=min(ws.max_row,16))); ws.add_chart(chart,'I2')
    mws=wb.create_sheet('MSP Growth'); mws.append(['Crop','Year','MSP (Rs/quintal)','YoY Growth %'])
    for r in mg.fillna('').itertuples(index=False): mws.append(list(r))
    line=LineChart(); line.title='MSP trajectory by record'; line.add_data(Reference(mws,min_col=3,min_row=1,max_row=mws.max_row),titles_from_data=True); line.set_categories(Reference(mws,min_col=2,min_row=2,max_row=mws.max_row)); mws.add_chart(line,'F2')
    wb.save(ROOT/'excel/State_Yield_Summary.xlsx')

def figures(state, vol, mg):
    dash=ROOT/'dashboard'
    top=state[state['headline_eligible']].sort_values('yield_stddev',ascending=False).head(10)
    font_path='/System/Library/Fonts/Supplemental/Arial.ttf'
    try: font=ImageFont.truetype(font_path,18); title_font=ImageFont.truetype(font_path,30)
    except OSError: font=title_font=ImageFont.load_default()
    W,H=1200,650
    im=PILImage.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im); d.text((45,25),'Highest yield volatility: major agricultural states',fill='#17352c',font=title_font)
    mx=float(top.yield_stddev.max()); y=75
    for r in top.itertuples():
        d.text((45,y+8),r.state,fill='#222',font=font); x=270; width=int(800*r.yield_stddev/mx); d.rectangle((x,y,x+width,y+28),fill='#c97c23'); d.text((x+width+8,y+8),f'{r.yield_stddev:,.0f}',fill='#222',font=font); y+=52
    d.text((270,610),'Yield standard deviation (kg/hectare)',fill='#555',font=font); im.save(dash/'yield_volatility.png')
    im=PILImage.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im); d.text((45,25),'MSP growth for selected supported crops',fill='#17352c',font=title_font)
    palette=['#c97c23','#1f4e78','#4f7d3a','#9b4a6d','#756bb1','#168a8a','#777777','#cc5500']; lo=float(mg.msp_value.min()); hi=float(mg.msp_value.max())
    for i,(crop,g) in enumerate(mg.groupby('crop')):
        color=palette[i%len(palette)]; pts=[]
        for r in g.itertuples(): pts.append((220+(r.year-2013)*220,550-int((r.msp_value-lo)/(hi-lo)*360)))
        d.line(pts,fill=color,width=3)
        for p in pts:d.ellipse((p[0]-4,p[1]-4,p[0]+4,p[1]+4),fill=color)
        legend_y=100+i*55
        d.rectangle((850,legend_y+4,870,legend_y+24),fill=color)
        d.text((882,legend_y),crop,fill='#222',font=font)
    d.text((850,55),'Legend',fill='#17352c',font=font)
    for year in [2013,2014,2015]: d.text((220+(year-2013)*220,580),str(year),fill='#555',font=font)
    d.text((45,100),f'Rs/quintal\n{hi:,.0f}',fill='#555',font=font); d.text((45,540),f'{lo:,.0f}',fill='#555',font=font); im.save(dash/'msp_growth.png')

def build_dashboard(state, vol, prod, mg):
    top=state[state['headline_eligible']].sort_values('yield_stddev',ascending=False).head(10)
    rows=''.join(f'<tr><td>{r.state}</td><td>{r.avg_yield:,.0f}</td><td>{r.yield_stddev:,.0f}</td><td>{int(r.risk_rank)}</td></tr>' for r in top.itertuples())
    html=f'''<!doctype html><html><head><meta charset="utf-8"><title>India Agricultural Risk Analytics</title><style>body{{font-family:Arial;background:#f5f4ee;color:#17352c;margin:0}}header{{background:#17352c;color:#fff;padding:32px 8%}}main{{max-width:1100px;margin:28px auto;padding:0 20px}}.cards{{display:flex;gap:18px;flex-wrap:wrap}}.card{{background:#fff;padding:18px;border-radius:10px;box-shadow:0 1px 4px #bbb;min-width:190px}}.n{{font-size:28px;font-weight:bold;color:#b96922}}img{{max-width:100%;background:#fff;border-radius:10px;margin-top:18px}}table{{width:100%;background:#fff;border-collapse:collapse}}th,td{{padding:10px;border-bottom:1px solid #ddd;text-align:left}}.note{{padding:15px;background:#fff1d6;border-left:5px solid #c97c23}}</style></head><body><header><h1>India Agricultural Risk Analytics</h1><p>2010-2015 MSP-aligned crop risk baseline (8 food-grain/commercial crops) | Decision support for policy and agri-insurance</p></header><main><p class="note"><strong>Data readiness:</strong> rainfall visuals and correlation are intentionally pending the official IMD district extract. This dashboard does not infer rainfall risk from crop data.<br><strong>Scope:</strong> Analysis is limited to MSP-tracked crops for unit consistency - see the README for full data quality notes.<br><strong>Headline ranking floor:</strong> at least 5 years and 5 districts; smaller states/UTs remain in the full CSV as indicative only.</p><div class="cards"><div class="card"><small>Records analysed</small><div class="n">{pd.read_csv(ROOT/'data/clean/crop_production_clean.csv').shape[0]:,}</div></div><div class="card"><small>States / UTs</small><div class="n">{len(state)}</div></div><div class="card"><small>Highest-risk headline state</small><div class="n">{top.iloc[0].state}</div></div></div><h2>Where should validation start?</h2><p>Major agricultural states only (minimum five years and five districts).</p><img src="yield_volatility.png" alt="Yield volatility chart"><table><tr><th>State</th><th>Average yield</th><th>Yield volatility</th><th>Risk rank</th></tr>{rows}</table><h2>Is MSP keeping pace?</h2><img src="msp_growth.png" alt="MSP growth chart"><p>Use the crop filter in a BI tool after loading the clean CSV outputs. The accompanying SQL script defines the rainfall-enabled composite risk score.</p></main></body></html>'''
    (ROOT/'dashboard/index.html').write_text(html)

def build_pdf(validation, state, vol, prod):
    out=ROOT/'docs/India_Agricultural_Risk_Case_Study.pdf'; styles=getSampleStyleSheet(); styles.add(ParagraphStyle('Small',parent=styles['BodyText'],fontSize=9,leading=12)); doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=1.7*cm,leftMargin=1.7*cm,topMargin=1.5*cm,bottomMargin=1.5*cm)
    story=[Paragraph('Rainfall Risk & Farm Economics',styles['Title']),Paragraph('A district-level agricultural risk baseline for India',styles['Heading2']),Spacer(1,10),Paragraph('<b>Business problem.</b> Which state-crop combinations warrant the earliest resilience review, and can MSP growth be considered adequate protection? This is relevant to state agriculture departments, agri-insurers and procurement planners.',styles['BodyText']),Spacer(1,8),Paragraph('<b>Data & approach.</b> The project cleans Government of India OGD-origin district crop production records for 2010-2015, calculates yield as production per cultivated hectare, and pairs the results with an MSP reference series. SQL queries support reproducible ranking, trend and quality checks.',styles['BodyText']),Spacer(1,8),Paragraph('<b>Key findings available in this release.</b>',styles['Heading2'])]
    headline = state[state['headline_eligible']].sort_values('yield_stddev',ascending=False)
    for item in [f'The cleaned baseline contains {validation.iloc[0,1]:,} crop records across {validation.iloc[4,1]} states/UTs.', 'Yield and volatility analysis is scoped to 8 MSP-tracked crops with consistent production units; crops reported in non-comparable units (for example, coconut in nut count) are excluded from yield comparisons to avoid distorted risk rankings.', 'Headline volatility rankings require at least five years and five districts; small states and UTs remain in the full dataset but are treated as indicative only.', f'The top headline state-level volatility review queue is led by {headline.iloc[0].state}; this is a prioritization signal, not causal evidence.',f'MSP is represented as an announced Rs/quintal support price and must not be treated as realized farm income.']:
        story += [Paragraph('• '+item,styles['BodyText']),Spacer(1,4)]
    story += [Spacer(1,8),Image(str(ROOT/'dashboard/yield_volatility.png'),width=16*cm,height=8.9*cm),Paragraph('Figure 1. Headline yield-volatility baseline for major agricultural states identifies where field validation should begin (minimum five years and five districts; MSP-aligned crop scope).',styles['Small']),Spacer(1,8),Image(str(ROOT/'dashboard/msp_growth.png'),width=16*cm,height=8.9*cm),Paragraph('Figure 2. MSP time series is a policy-price context, not an income outcome.',styles['Small']),PageBreak(),Paragraph('Recommendation',styles['Heading2']),Paragraph('Prioritize field validation and resilience interventions for the highest-volatility state-crop combinations. Load audited IMD district rainfall before separating weather-sensitive areas from irrigation, input, pest or reporting risks. Do not expand MSP-based protection solely from this baseline.',styles['BodyText']),Spacer(1,8),Paragraph('Estimated impact',styles['Heading2']),Paragraph('A defensible hectare-level impact estimate requires an irrigation/area exposure denominator and a rainfall-linked yield-loss estimate. This release deliberately withholds a numeric impact estimate until those inputs are available.',styles['BodyText']),Spacer(1,8),Paragraph('Rainfall analysis readiness',styles['Heading2']),Paragraph('The repository includes the required rainfall schema and tested SQL joins. Once `data/raw/rainfall_source.csv` is supplied from the IMD catalogue, the next run will calculate deviations, deficit categories, rolling rainfall averages and the crop-rainfall join. Correlation, t-test and confidence intervals remain pending rather than being overstated.',styles['BodyText']),Spacer(1,8),Paragraph('Limitations',styles['Heading2']),Paragraph('Data ends in 2015; calculated yield can reflect reporting and area-quality issues; district naming requires an auditable match table; and the analysis does not include soil, irrigation coverage, input costs, insurance uptake or procurement realization. Yield comparisons are limited to 8 MSP-tracked crops because the full source contains non-comparable production units, such as coconut reported in nut count. Small states and UTs are retained in the full output but excluded from headline rankings unless they meet the five-year and five-district minimum.',styles['BodyText'])]
    doc.build(story)

if __name__ == '__main__':
    crop=clean_crop(); msp=msp_data(); validation,vol,state,prod,mg=run_analysis(crop,msp); build_excel(state,vol,mg); figures(state,vol,mg); build_dashboard(state,vol,prod,mg); build_pdf(validation,state,vol,prod); print('Built clean data, Excel workbook, dashboard and PDF case study.')
