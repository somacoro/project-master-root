"""Convert the native line chart template to a value-scaled XY chart.
The special point x=351 belongs on a continuous scale between 240 and 360."""
from lxml import etree as ET
from io import BytesIO
from openpyxl import load_workbook
from openpyxl.styles import Font
import copy
C='{http://schemas.openxmlformats.org/drawingml/2006/chart}'
A='{http://schemas.openxmlformats.org/drawingml/2006/main}'
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
def sub(e,n,**kw):return ET.SubElement(e,C+n,**kw)
def elem(e,n,v):return sub(e,n,val=str(v))
def xydata(e,n,col,xs):
 child=sub(e,n);ref=sub(child,'numRef')
 sub(ref,'f').text=f"'Chart Data'!$"+col+'$2:$'+col+'$'+str(1+len(xs))
 cache=sub(ref,'numCache')
 sub(cache,'formatCode').text='General'
 elem(cache,'ptCount',len(xs))
 for i,v in enumerate(xs):sub(sub(cache,'pt',idx=str(i)),'v').text=format(v,'.16g')
def native_chart(b,workbook):
 root=ET.fromstring(b)
 chart=root.find(C+'chart')
 plot=chart.find(C+'plotArea')
 old=plot.find(C+'lineChart')
 new=ET.Element(C+'scatterChart')
 elem(new,'scatterStyle','lineMarker');elem(new,'varyColors',0)
 leg=chart.find(C+'legend')
 txp=leg.find(C+'txPr')
 wb=load_workbook(BytesIO(workbook));ws=wb.active
 for row in list(ws.merged_cells.ranges):ws.unmerge_cells(str(row))
 ws.delete_rows(1,ws.max_row)
 def txt(r,c,value,bold=False):
  cell=ws.cell(r,c);cell.value=value
  cell.font=Font(name='Hiragino Sans',sz=11,bold=bold,color='102F4B')
 xs=[0,120,240,351,360,480,600,720,727.5]
 for i,(s,col,vcol,den,color) in enumerate(zip(old.findall(C+'ser'),['A','C'],['B','D'],[727.5,360],['006B62','B4430B'])):
  t=sub(new,'ser');elem(t,'idx',i);elem(t,'order',i)
  title=['③ 現在量を維持','② 360 m²で十分'][i]
  sub(sub(t,'tx'),'v').text=title
  t.append(copy.deepcopy(s.find(C+'spPr')))
  marker=sub(t,'marker');elem(marker,'symbol','none')
  point=sub(t,'dPt');elem(point,'idx',3)
  marker=copy.deepcopy(s.find(C+'marker'));marker.find(C+'size').set('val','8');point.append(marker)
  dl=sub(t,'dLbls')
  for j in range(len(xs)):
   label=sub(dl,'dLbl');elem(label,'idx',j)
   if j!=3:elem(label,'delete',1);continue
   sub(label,'numFmt',formatCode=('"　"0.000' if i==0 else '0.000" "'),sourceLinked='0')
   sty=copy.deepcopy(txp)
   for v in sty.iter(A+'defRPr'):v.set('b','1');v.set('sz','1350')
   for v in sty.iter(A+'srgbClr'):v.set('val',color)
   label.append(sty)
   elem(label,'dLblPos','r' if i==0 else 'l')
   for k in ['showLegendKey','showVal','showCatName','showSerName']:elem(label,k,1 if k=='showVal' else 0)
  sub(dl,'numFmt',formatCode='0.000',sourceLinked='0')
  dl.append(copy.deepcopy(sty))
  elem(dl,'showVal',1)
  ys=[min(x/den,1) for x in xs]
  xydata(t,'xVal',col,xs);xydata(t,'yVal',vcol,ys)
  elem(t,'smooth',0)
  txt(1,1+2*i,'芝生の利用可能面積（m²）',True);txt(1,2+2*i,title+'（満足度）',True)
  for j,(x,y) in enumerate(zip(xs,ys)):txt(j+2,1+2*i,x);txt(j+2,2+2*i,y)
 # Value-linked guide line and a caption on the horizontal axis.
 t=sub(new,'ser');elem(t,'idx',2);elem(t,'order',2);sub(sub(t,'tx'),'v').text='351 m²'
 sp=sub(t,'spPr');ln=ET.SubElement(sp,A+'ln',w='19050');ET.SubElement(ET.SubElement(ln,A+'solidFill'),A+'srgbClr',val='536775')
 ET.SubElement(ln,A+'prstDash',val='dash');elem(sub(t,'marker'),'symbol','none')
 xydata(t,'xVal','E',[351,351]);xydata(t,'yVal','F',[0,0.975]);elem(t,'smooth',0)
 txt(1,5,'着目する面積（m²）',True);txt(1,6,'補助線の下端と上端',True)
 for j,v in enumerate((0,0.975),2):txt(j,5,351);txt(j,6,v)
 for col in 'ABCDEF':ws.column_dimensions[col].width=31
 ws.merge_cells('A13:F13')
 txt(13,1,'Source: 渡邊聡磨、修士論文09-r8、4.3節、式（4.1）、表4.2。説明例。面積 f に対し維持 min(f / 727.5, 1)、目標 min(f / 360, 1) を表示。')
 le=ET.Element(C+'legendEntry');elem(le,'idx',2);elem(le,'delete',1);leg.insert(1,le)
 for a in old.findall(C+'axId'):new.append(copy.deepcopy(a))
 plot.replace(old,new)
 x=plot.find(C+'catAx');x.tag=C+'valAx'
 sc=x.find(C+'scaling');elem(sc,'max',750);elem(sc,'min',0)
 elem(x,'crossBetween','midCat');elem(x,'majorUnit',150)
 y=plot.findall(C+'valAx')[1];y.find(C+'crossBetween').set('val','midCat')
 x.find(C+'numFmt').set('formatCode','0')
 ext=sub(root,'externalData');ext.set(R+'id','rIdChartSnapshot1');elem(ext,'autoUpdate',0)
 out=BytesIO();wb.save(out)
 return ET.tostring(root,encoding='utf-8',xml_declaration=True),out.getvalue()

