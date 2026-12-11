from pathlib import Path
import json,datetime,math,collections
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment,Border,Side
from openpyxl.worksheet.table import Table,TableStyleInfo
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.dimensions import ColumnDimension
R=Path(__file__).resolve().parents[1];data=json.loads((R/'bills.json').read_text());items=data['bills'];date=data['as_of'];site='https://rohanvulcan.github.io/wv-ai-legislation-tracker/';w=Workbook();w.remove(w.active)
navy='163248';teal='006A65';gray='456375';sand='F5F1E8';ink='193348'
fill=lambda c:PatternFill('solid',fgColor=c)
def header(s,t,d,n):
 s.sheet_view.showGridLines=False;s.merge_cells(start_row=1,start_column=1,end_row=1,end_column=n);c=s['A1'];c.value=t;c.fill=fill(navy);c.font=Font(name='Calibri',size=18,bold=True,color='FFFFFF');c.alignment=Alignment(vertical='center',indent=1);s.row_dimensions[1].height=38;s.merge_cells(start_row=2,start_column=1,end_row=2,end_column=n);c=s['A2'];c.value=d;c.font=Font(name='Calibri',size=11,color=navy);c.fill=fill('DAEBE7');c.alignment=Alignment(vertical='center',wrap_text=True,indent=1);s.row_dimensions[2].height=32;s.sheet_properties.pageSetUpPr.fitToPage=True;s.page_setup.orientation='landscape';s.page_setup.paperSize=s.PAPERSIZE_A3;s.page_setup.fitToWidth=1;s.page_setup.fitToHeight=0;s.print_options.horizontalCentered=True;s.oddFooter.center.text='WEST VIRGINIA  /  AI LEGISLATION     •     Page &P of &N';s.sheet_properties.pageSetUpPr.autoPageBreaks=False;s.sheet_view.zoomScale=85

def grid(s,names,width,records,links=(),table='Table',heights=None):
 for j,(k,v) in enumerate(zip(names,width),1):
  c=s.cell(4,j,k);c.font=Font(name='Calibri',bold=True,color='FFFFFF');c.fill=fill(teal);c.alignment=Alignment(vertical='center',wrap_text=True);s.column_dimensions[L(j)].width=v
 s.row_dimensions[4].height=29
 for i,record in enumerate(records,5):
  for j,v in enumerate(record,1):
   c=s.cell(i,j,v);c.font=Font(name='Calibri',size=11,color=ink,bold=(j==1));c.alignment=Alignment(vertical='top',wrap_text=True);c.fill=fill('FFFFFF' if i%2 else 'EFF5F4');
   if isinstance(v,datetime.date):c.number_format='mmm d, yyyy'
   if j in links and v:
    c.hyperlink=v;c.font=Font(name='Calibri',size=10,color='006965',underline='single');
   if v in ('Enacted','Not enacted'):c.font=Font(name='Calibri',bold=True,color=teal if v=='Enacted' else '704C2B')
  s.row_dimensions[i].height=(heights(record) if heights else 46)
 last=4+len(records);ref=f'A4:{L(len(names))}{last}';tb=Table(displayName=table,ref=ref);tb.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showRowStripes=False,showColumnStripes=False,showFirstColumn=False,showLastColumn=False);s.add_table(tb);s.freeze_panes='C5';s.print_title_rows='1:4';s.print_area=f'A1:{L(len(names))}{last}'
for title,scope in [('Bills','Regulatory'),('Related policy','Related policy')]:
 ls=[x for x in items if x['scope']==scope];s=w.create_sheet(title);s.sheet_properties.tabColor=teal if title=='Bills' else 'B48544';header(s,'West Virginia  |  '+('AI regulatory bills' if title=='Bills' else 'Related policy — separate from bill count'),f'{len(ls)} measures  •  2025–26  •  Official records checked {date}  •  Filters in row 4. Policy notes distinguish proposals from enacted language.',13)
 rec=[[x['bill_number'],x['session'],x['short_title'],x['lead_sponsor'],x['topic'],x['status'],datetime.date.fromisoformat(x['last_action_date']),x['last_action'],x['url'],x['why'],'; '.join(x['tags']),x['status_detail'],x['text_url']] for x in ls];grid(s,['Bill number','Session','Official short title','Lead sponsor','Primary topic','Current status','Last action date','Latest dated action','Official bill page','What the bill would regulate or affect','All topics','Disposition detail','Supporting bill text'],[13,17,54,24,25,18,20,42,40,69,36,41,45],rec,(9,13),'RegulatoryBills' if title=='Bills' else 'RelatedMeasures',lambda a: max(63,15*(1+max(math.ceil(len(a[k])/v) for k,v in [(2,50),(9,64),(11,38),(8,38)]))))
s=w.create_sheet('Guide');header(s,'Reading and maintaining this tracker','Scope, sources and delivery  /  December 2026 baseline',3)
rc=[['Scope','Bills sheet','One row per introduced House or Senate bill. Includes omnibus provisions that govern AI, facial recognition, AI-generated imagery or consequential automated profiling. Companion bills remain separate.'],['Boundary','Related policy','Related appropriations, tax rules, optional uses, biometric inputs and vote-count algorithm studies are shown separately. General data-center regulation, resolutions, generic automation, and unchanged references to AI are outside the main count.'],['Sources','Legislative record','The two official All Bills indexes contain 2,460 entries in 2025 and 2,777 in 2026. Filed texts (including committee-originated versions) were keyword-screened; candidate provisions and later texts were checked against bill histories. 2025 SB 51 was withdrawn and has no posted bill text.'],['Special sessions','State archive','The official session archive lists only the two regular sessions for this biennium as of December 10. Special-session index slots 1X through 7X were also checked for each year. See Session coverage.'],['Status','Not enacted','Regular sessions ended April 12, 2025 and March 14, 2026. A last committee referral does not mean a closed-session bill is still pending. “Enacted” describes the whole bill; see the policy note for provisions removed before passage.'],['Dates','Legislative actions','The date is the greatest date in the official Actions table. Ties follow the order posted. Includes chapter entries; excludes undated effective-date captions. Dates may differ from the All Bills index or a signing date.'],['Topics','Filtering','Primary topic sorts the spreadsheet. Use Contains in All topics for cross-cutting provisions. The dashboard topic filter matches any tag; e.g., HB 4770 appears under insurance, health care and AI chatbots.'],['Updates','Weekly alert','Monday at 13:00 UTC; covers the preceding Monday–Sunday, Eastern dates. Checks action histories and screens all newly posted 2027 regular-session titles and filed texts. Possible matches require analyst review. A first midweek check covers week to date.'],['Keep a copy','Editing','Add local notes in new columns or a separate sheet. A newly downloaded workbook is a fresh snapshot and will not preserve your local changes.'],['Dashboard','Public view',site],['Weekly notices','Issue archive','https://github.com/rohanVulcan/wv-ai-legislation-tracker/issues'],['Session archive','Official reference',data['session_archive']]]
grid(s,['Item','Meaning','Explanation or link'],[22,27,110],rc,(), 'ReadingGuide',lambda r:54 if len(r[2])>150 else 40)
for i in range(14,17):
 c=s.cell(i,3)
 if str(c.value).startswith('https'):c.hyperlink=c.value;c.font=Font(color=teal,underline='single')
s=w.create_sheet('Session coverage');header(s,'Search coverage  |  Session register','Archive check as of December 10, 2026. “No session listed” is not a zero-bill count for a session that convened.',5);rc=[]
for y,n in [(2025,2460),(2026,2777)]:
 for i in range(8):
  code='RS' if not i else f'{i}X';rc.append([y,'Regular' if not i else f'Special {i}',n if not i else None,'Indexed and screened' if not i else 'No session listed',f'https://www.wvlegislature.gov/Bill_Status/Bills_all_bills.cfm?year={y}&sessiontype={code}&btype=bill'])
grid(s,['Year','Session slot','Indexed entries','Finding','Official index'],[12,19,19,37,100],rc,(5,),'CoverageIndex',lambda a:32)
w.properties.title='West Virginia AI legislation tracker';w.properties.subject='2025–26 filed legislation';w.properties.creator='Legislative monitoring';w.save(R/'WV_AI_Legislation_Tracker.xlsx')
