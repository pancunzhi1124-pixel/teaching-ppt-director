"""给已有 PPTX 的指定对象添加原生动画。读取母本并写入新文件。Python 3.10+ / lxml。"""
from pathlib import Path
from zipfile import ZipFile
import posixpath,json,sys,itertools,re,argparse,os
from lxml import etree as E
from copy import deepcopy
ROOT=Path(__file__).resolve().parent.parent
P='{http://schemas.openxmlformats.org/presentationml/2006/main}'
A='{http://schemas.openxmlformats.org/drawingml/2006/main}'
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
M='{http://schemas.openxmlformats.org/markup-compatibility/2006}'
P14='{http://schemas.microsoft.com/office/powerpoint/2010/main}'
P159='{http://schemas.microsoft.com/office/powerpoint/2015/09/main}'
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sub(o,n,**attr):return E.SubElement(o,P+n,**{k:str(v) for k,v in attr.items()})
def xml(el):return E.tostring(el,encoding='UTF-8',xml_declaration=True,standalone=True)
def has(n,t):return n.find('.//'+P+t) is not None
def placements(r):
 out={}
 for o in r.find('./'+P+'cSld/'+P+'spTree'):
  if o.tag not in [P+x for x in ('sp','pic','grpSp','cxnSp','graphicFrame','contentPart')]:continue
  node=o.find('./*/'+P+'cNvPr')
  if node is not None:out[node.get('id')]=node.get('name','')
 return out
def resolve(names,key):
 if isinstance(key,int) or str(key).startswith('#'):
  v=str(key).lstrip('#')
  if v not in names:raise ValueError('未找到形状 ID '+v)
  return v
 matches=[i for i,t in names.items() if t==key]
 if len(matches)!=1:raise ValueError('对象名缺失或不唯一，改用 #ID 指定 '+str(key))
 return matches[0]
def insert(r,n,before):
 for k,x in enumerate(r):
  if x.tag in before:r.insert(k,n);return
 r.append(n)
def transition(r,kind,ms,replace=False):
 if not 1<=ms<=60000:raise ValueError('切换时长应在 1 到 60000 毫秒内')
 old=[n for n in r if n.tag==P+'transition' or n.tag==M+'AlternateContent' and has(n,'transition')]
 if old and not replace:raise ValueError('本页已有切换。需要替换时显式指定 replaceTransition。')
 for n in old:r.remove(n)
 def trans():
  return E.Element(P+'transition',{'advClick':'1','spd':'fast' if ms<650 else 'med' if ms<1150 else 'slow',P14+'dur':str(ms)},nsmap={'p14':P14[1:-1]})
 n=trans()
 if kind.startswith('morph'):
  n=E.Element(M+'AlternateContent',nsmap={'mc':M[1:-1],'p159':P159[1:-1]})
  t=trans();E.SubElement(t,P159+'morph',option={'morph':'byObject','morphWords':'byWord','morphChars':'byChar'}[kind])
  E.SubElement(n,M+'Choice',Requires='p159').append(t)
  t=trans();sub(t,'fade');E.SubElement(n,M+'Fallback').append(t)
 else:
  typ,_,d=kind.partition(':')
  if typ in ['wipe','push','cover','pull','pan','randomBar','blinds','checker','comb','strips','zoom','split']:
   ok={'wipe':'l r u d','push':'l r u d','cover':'l r u d lu ru ld rd','pull':'l r u d lu ru ld rd','randomBar':'horz vert','blinds':'horz vert','checker':'horz vert','comb':'horz vert','strips':'lu ru ld rd','zoom':'in out','split':'horz-in horz-out vert-in vert-out'}
   if d not in ok.get(typ,'').split():raise ValueError(kind)
   if typ=='split':sub(n,typ,orient=d.split('-')[0],dir=d.split('-')[1])
   else:sub(n,typ,dir=d)
  elif typ=='wheel' and d in ('1','2','3','4','8'):sub(n,typ,spokes=d)
  elif typ in ['circle','diamond','dissolve','fade','cut','newsflash','plus','random','wedge']:sub(n,typ)
  else:raise ValueError(kind)
 insert(r,n,{P+'timing',P+'extLst'})
def sequence(parent,ids,target=None):
 s=sub(parent,'seq',concurrent=1,nextAc='seek')
 if target is None:
  c=sub(s,'cTn',id=next(ids),dur='indefinite',nodeType='mainSeq')
  for k in ['Prev','Next']:
   sub(sub(sub(sub(s,k.lower()+'CondLst'),'cond',evt='on'+k,delay=0),'tgtEl'),'sldTgt')
 else:
  c=sub(s,'cTn',id=next(ids),restart='whenNotActive',fill='hold',evtFilter='cancelBubble',nodeType='interactiveSeq')
  sub(sub(sub(sub(c,'stCondLst'),'cond',evt='onClick',delay=0),'tgtEl'),'spTgt',spid=target)
  sub(sub(c,'endSync',evt='end',delay=0),'rtn',val='all')
 return c,sub(c,'childTnLst')
def build(parent,ids,mode,main,at):
 box=E.Element(P+'par');parent.insert(at,box)
 ct=sub(box,'cTn',id=next(ids),fill='hold')
 st=sub(ct,'stCondLst');sub(st,'cond',delay=0 if mode=='trigger' else 'indefinite')
 if mode=='auto':sub(sub(st,'cond',evt='onBegin',delay=0),'tn',val=main)
 w=sub(sub(sub(ct,'childTnLst'),'par'),'cTn',id=next(ids),fill='hold')
 sub(sub(w,'stCondLst'),'cond',delay=0)
 return sub(w,'childTnLst')
def motion(effect,tgt,ids,first,scale,protos):
 kind=effect['op'];data=effect.get('arg');delay=round(effect.get('delay',0)*scale)
 dur=max(2,round(effect['ms']*scale))
 if dur>3600000 or delay<0:raise ValueError('时长超限')
 lookup={'in':'entr-10-0','out':'exit-10-0','wipe':'entr-22-2','erase':'exit-22-2','path':'path-0-0','scale':'emph-6-0','spin':'emph-8-0','color':'emph-3-2','grow':'entr-53-16'}
 key=lookup[kind]
 if kind in ('wipe','erase'):
  idx={'right':2,'left':8,'up':1,'down':4}[data];key=key[:-1]+str(idx)
 e=E.fromstring(protos[key].encode())
 e.attrib.pop('grpId',None)
 e.set('nodeType','clickEffect' if first else 'withEffect')
 e.find(P+'stCondLst/'+P+'cond').set('delay',str(delay))
 for i in e.iter(P+'cTn'):
  i.set('id',str(next(ids)))
  if i.get('dur') and i.get('dur')!='1':i.set('dur',str(dur))
 for t in e.iter(P+'spTgt'):t.set('spid',tgt)
 if kind in ('out','erase'):
  for c in e.iter(P+'set'):
   for j in c.iter(P+'cond'):j.set('delay',str(dur-1))
 if kind=='color':
  e.find('.//'+A+'srgbClr').set('val',data.lstrip('#'))
  for it in list(e.findall(P+'iterate')):e.remove(it)
 if kind in ('wipe','erase'):e.find('.//'+P+'animEffect').set('filter','wipe('+data+')')
 if kind=='path':
  q=e.find('.//'+P+'animMotion')
  for rc in list(q.findall(P+'rCtr')):q.remove(rc)
  q.attrib.pop('ptsTypes',None)
  q.set('path',' '.join(('M' if i==0 else 'L')+f' {x/1280:.7f} {y/720:.7f}' for i,(x,y) in enumerate(data))+' E')
  e.set('accel','20000');e.set('decel','40000')
 if kind=='spin':e.find('.//'+P+'animRot').set('by',str(round(data*60000)))
 if kind=='scale':
  q=e.find('.//'+P+'by')
  q.set('x',str(round(data[0]*100000)));q.set('y',str(round(data[1]*100000)))
 if kind=='grow':
  for a in e.iter(P+'anim'):
   ax=a.find('.//'+P+'attrName').text
   val=a.find('.//'+P+'tav/'+P+'val');val.clear()
   sub(val,'strVal',val=str(data[0] if ax=='ppt_w' else data[1])+'*#'+ax)
 if effect.get('bounce'):
  for i in e.iter(P+'cTn'):
   if i.get('dur') and i.get('dur')!='1':i.set('autoRev','1')
 return e
def patch(r,groups,mapping=None,speed=1,prefer_click=False):
 if not groups:return
 if any(g.get('mode') not in ('auto','click','trigger') or not g.get('actions') or g['mode']=='trigger' and not g.get('target') for g in groups):raise ValueError('需要有效的点击组、目标和动作。')
 names=placements(r);mapping=mapping or {}
 if not 0.1<=speed<=10:raise ValueError('速度范围为 0.1 到 10')
 req={a['role'] for g in groups for a in g['actions']}|{g['target'] for g in groups if g.get('target')}
 unused=set(mapping)-req
 if unused:raise ValueError('多余的角色映射 '+str(unused))
 tgt={k:resolve(names,mapping.get(k,k)) for k in req}
 for group in groups:
  for action in group['actions']:
   if action['op']=='color' and not re.fullmatch('[0-9a-fA-F]{6}',action['arg'].lstrip('#')):raise ValueError('RGB 颜色需要六位十六进制数字')
   if action['op']=='path' and len(action.get('arg',[]))<2:raise ValueError('路径至少需要两个点')
   if action['ms']<=0:raise ValueError('时长必须为正数')
 if len(set(tgt.values()))!=len(tgt):raise ValueError('每个角色应绑定独立对象')
 if any(has(n,'timing') for n in r if n.tag==M+'AlternateContent'):raise ValueError('兼容分支含动画，未写入')
 protos=load(Path(__file__).with_name('fxdata')/'timings.json')
 t=r.find(P+'timing')
 ids=itertools.count(max([int(x.get('id')) for x in r.iter(P+'cTn')]+[0])+1)
 if t is None:
  t=E.Element(P+'timing');insert(r,t,{P+'extLst'})
  root=sub(sub(sub(t,'tnLst'),'par'),'cTn',id=next(ids),dur='indefinite',restart='never',nodeType='tmRoot');sub(root,'childTnLst')
 root=t.find('.//'+P+'cTn[@nodeType="tmRoot"]')
 if root is None:raise ValueError('无法安全合并本页时间轴')
 tree=root.find(P+'childTnLst')
 main=tree.find('.//'+P+'cTn[@nodeType="mainSeq"]')
 if main is None:main,seq=sequence(tree,ids)
 else:seq=main.find(P+'childTnLst')
 if seq is None:seq=sub(main,'childTnLst')
 existing={n.get('spid') for n in tree.iter(P+'spTgt')}
 colliding=set(tgt.values())&existing
 if colliding:raise ValueError('所选对象已有动画，已保留原稿。请换一组新对象 '+str(colliding))
 intro=0
 for g in groups:
  mode=g['mode']
  if mode=='trigger' and not prefer_click:
   _,li=sequence(tree,ids,tgt[g['target']])
  else:
   if mode=='trigger':mode='click'
   li=seq
  dest=build(li,ids,mode,main.get('id'),intro if mode=='auto' else len(li))
  if mode=='auto':intro+=1
  for j,act in enumerate(sorted(g['actions'],key=lambda a:a['delay'])):
   sub(dest,'par').append(motion(act,tgt[act['role']],ids,mode!='auto' and j==0,1/speed,protos))
 if not len(seq):main.remove(seq)
def slides(z):
 rels={i.get('Id'):i.get('Target') for i in E.fromstring(z.read('ppt/_rels/presentation.xml.rels'))}
 return [posixpath.normpath(posixpath.join('ppt',rels[s.get(R+'id')])).lstrip('/') for s in E.fromstring(z.read('ppt/presentation.xml')).iter(P+'sldId')]
def find(n):
 if not str(n).isdigit():raise ValueError('效果编号应为数字')
 p=list((ROOT/'effects').glob(f'{int(n):03d}_*/spec.json'))
 if len(p)!=1:raise ValueError('编号未找到或重复')
 return p[0].parent
def apply(src,dst,jobs):
 dst=Path(dst)
 if dst.suffix.lower()!='.pptx' or Path(src).suffix.lower()!='.pptx':raise ValueError('仅支持 .pptx')
 if dst.exists():raise FileExistsError('请指定新的文件名，原文件不会被覆盖')
 if not jobs:raise ValueError('空任务')
 touched={}
 with ZipFile(src) as z:
  parts=slides(z)
  def page(n):
   if n<1 or n>len(parts):raise ValueError('页码超出范围 '+str(n))
   p=parts[n-1]
   if p not in touched:touched[p]=E.fromstring(z.read(p))
   return touched[p]
  for job in jobs:
   pg=int(job['page'])
   if 'transition' in job:
    transition(page(pg),job['transition'],int(job.get('ms',700)),job.get('replaceTransition',False))
    continue
   if 'groups' in job:
    patch(page(pg),job['groups'],job.get('map'),float(job.get('speed',1)),job.get('clickOnly',False))
    continue
   if not 701<=int(job['effect'])<=760:raise ValueError('上游版式请用 sample 或按对应 recipe 操作')
   d=find(job['effect']); spec=load(d/'animations.json')
   for k,row in enumerate(spec['pages']):
    slide=page(pg+k)
    mp=job.get('map',{}) if 'maps' not in job else job['maps'][k]
    if row.get('transition'):transition(slide,row['transition'],row['ms'],job.get('replaceTransition',False))
    patch(slide,row['groups'],mp,float(job.get('speed',1)),job.get('clickOnly',False))
   if spec.get('pairs'):
    for j,role in enumerate(spec['pairs']):
     for k in (0,1):
      slide=page(pg+k);mp=job.get('map',{}) if 'maps' not in job else job['maps'][k]
      spid=resolve(placements(slide),mp.get(role,role))
      node=slide.find('.//'+P+'cNvPr[@id="'+spid+'"]')
      matched='!!fx'+str(job['effect'])+'_'+str(j)
      if matched in placements(slide).values() and node.get('name')!=matched:raise ValueError('与已有配对名冲突，请换目标')
      if node.get('name','').startswith('!!') and node.get('name')!=matched:raise ValueError('已有平滑配对，请先检查对象')
      node.set('name',matched)
  with ZipFile(dst,'x') as out:
   for i in z.infolist():out.writestr(i,xml(touched[i.filename]) if i.filename in touched else z.read(i))
def run():
 a=argparse.ArgumentParser(description=__doc__)
 a.add_argument('cmd',choices=['list','objects','apply','run','info','sample'])
 a.add_argument('input',nargs='?');a.add_argument('--page',type=int,default=1);a.add_argument('--effect',type=int);a.add_argument('--map',default='{}');a.add_argument('--out');a.add_argument('--speed',type=float,default=1);a.add_argument('--plan');a.add_argument('--click-only',action='store_true')
 opt=a.parse_args()
 if opt.cmd=='list':
  for x in load(ROOT/'effect-catalog.json')['effects']:print(x['id'],x['name'])
 elif opt.cmd=='info':print((find(opt.effect)/'recipe.md').read_text('utf8'))
 elif opt.cmd=='sample':
  ref=next((find(opt.effect)/'reference').glob('*.pptx'))
  with open(opt.out,'xb') as f:f.write(ref.read_bytes())
 elif opt.cmd=='objects':
  with ZipFile(opt.input) as z:
   for i,p in enumerate(slides(z),1):
    if opt.page in (0,i):print(i,json.dumps(placements(E.fromstring(z.read(p))),ensure_ascii=False))
 else:
  jobs=load(opt.plan) if opt.cmd=='run' else [dict(page=opt.page,effect=opt.effect,map=json.loads(opt.map),speed=opt.speed,clickOnly=opt.click_only)]
  apply(opt.input,opt.out,jobs)
if __name__=='__main__':run()
