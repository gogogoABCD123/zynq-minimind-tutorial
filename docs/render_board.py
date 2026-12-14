"""Run with reportlab on macOS. Generate A4 guide with live source excerpts."""
from pathlib import Path
import os
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont

here=Path(__file__).resolve().parent
fm.registerFont(TTFont('zh',os.getenv('CJK_FONT','/System/Library/Fonts/STHeiti Medium.ttc')))
c=Canvas(str(here/'Zynq-MiniMind-zh-TW.pdf'),pagesize=A4)
c.setTitle('Zynq-7020 × MiniMind2-Small | FPGA 實板設計與操作手冊')
c.setAuthor('gogogoABCD123')
navy,teal,pale,ink='#102943','#00736F','#E9F5F4','#203B50'
def rect(x,y,w,h,color):
    c.setFillColor(color);c.rect(x,y,w,h,stroke=0,fill=1)
def txt(x,y,s,size=10,col=ink,font='zh'):
    assert fm.stringWidth(s,font,size)+x<584,(s,x)
    c.setFont(font,size);c.setFillColor(col);c.drawString(x,y,s)
def para(s):
    global y
    line=''
    for ch in s:
        if fm.stringWidth(line+ch,'zh',10.6)>501:
            txt(44,y,line,10.6);y-=18;line=''
        line+=ch
    txt(44,y,line,10.6);y-=26
def code(lines):
    global y
    rect(42,y-12*len(lines)+2,511,12*len(lines)+14,navy)
    for line in lines:
        txt(51,y,line,min(8.6,810/max(1,len(line))),'#E6F4FA','Courier');y-=12
    y-=19
def diagram(rows):
    global y
    for row in rows:
        boxes=row.split(' > '); w=(510-22*(len(boxes)-1))/len(boxes)
        for j,label in enumerate(boxes):
            x=43+j*(w+22);rect(x,y-32,w,43,teal if j==1 else navy)
            for i,t in enumerate(label.split('/')):
                assert fm.stringWidth(t,'zh',10)<w,t
                txt(x+(w-fm.stringWidth(t,'zh',10))/2,y-5-15*i,t,10,'white')
            if j:
                c.setStrokeColor(teal);c.setLineWidth(1.4);c.line(x-20,y-10,x-3,y-10)
                for d in (-4,4):c.line(x-9,y-10+d,x-3,y-10)
        y-=52
    y-=4

pages=(here/'board-guide.md').read_text().split('\n# ')
for num,page in enumerate(pages,1):
    lines=iter(page.splitlines());title=next(lines).removeprefix('# ')
    key=f'p{num}';c.bookmarkPage(key);c.addOutlineEntry(title,key)
    rect(0,730,596,112,navy);rect(0,730,10,112,teal)
    txt(43,802,'ZYNQ  /  MINIMIND     +     HARDWARE LAB      01.00',10,'#74DECD','Helvetica-Bold')
    txt(43,757,title,22,'white');txt(516,800,'%02d'%num,16,'white','Helvetica-Bold')
    y=698;stripe=0
    for s in lines:
        if not s:continue
        if s.startswith('```'):
            block=[]
            for line in lines:
                if line=='```':break
                block.append(line)
            (diagram if s=='```diagram' else code)(block)
        elif s.startswith('## '):
            y-=7;txt(43,y,s[3:],14,teal);y-=24
        elif s.startswith('|'):
            if s.startswith('|---'):continue
            fields=s.strip('|').split('|');rect(42,y-6,511,21,pale if stripe%2==0 else '#F4F7FA');stripe+=1
            for pos,t in zip([49,187,335],fields):txt(pos,y,t.strip(),9.3)
            y-=21
        elif s.startswith('<!-- source '):
            path,a,b=s.split()[2:5];code((here.parent/path).read_text().splitlines()[int(a)-1:int(b)])
        elif s.startswith('https://'):
            txt(44,y,s,9,teal,'Helvetica');c.linkURL(s,(44,y-3,546,y+11));y-=20
        else:para(s)
    print(num,round(y),title);assert y>=32,(num,y)
    rect(42,43,511,1,teal);txt(43,25,'XC7Z020    /    ARM + FPGA     •     2026.12.14',8,ink,'Helvetica')
    txt(502,25,f'{num:02d}  /  {len(pages):02d}',9,teal,'Helvetica-Bold');c.showPage()
c.save()
