"""Static Interface Builder XML inspection; no UIKit execution."""
import xml.etree.ElementTree as ET
from dataclasses import dataclass

KINDS={'view','label','button','textField','textView','imageView','switch','slider','tableView','collectionView','stackView','scrollView','segmentedControl','navigationBar','tabBar','activityIndicatorView','progressView','stepper','datePicker','searchBar','webView','wkWebView'}
@dataclass
class Control:
    id:str
    kind:str
    title:str
    frame:tuple
    children:list
    actions:list
    segues:list

def parse(source):
    if '<!DOCTYPE' in source.upper() or '<!ENTITY' in source.upper():raise ValueError('DTD and entities are not supported')
    root=ET.fromstring(source)
    if root.tag!='document':raise ValueError('Not an Interface Builder document')
    def control(e):
        rect=e.find('rect[@key="frame"]'); frame=tuple(float(rect.get(k,'0')) for k in ('x','y','width','height')) if rect is not None else (0,0,0,0)
        state=e.find('state[@key="normal"]');title=e.get('text') or e.get('title') or e.get('placeholder') or (state.get('title') if state is not None else None) or e.get('image') or e.tag
        return Control(e.get('id',''),e.tag,title,frame,[control(c) for c in e.findall('./subviews/*') if c.tag in KINDS],[(a.get('selector',''),a.get('destination','')) for a in e.findall('./connections/action')],[(a.get('destination',''),a.get('kind','')) for a in e.findall('./connections/segue')])
    screens=[]
    for obj in root.findall('./scenes/scene/objects/*'):
        if obj.tag.endswith('Controller'):
            v=obj.find('view[@key="view"]');screens.append((obj.get('id',''),obj.get('customClass') or obj.get('storyboardIdentifier') or obj.tag,control(v) if v is not None else None,[(a.get('destination',''),a.get('kind','')) for a in obj.findall('./connections/segue')]))
    for obj in root.findall('./objects/*'):
        if obj.tag in KINDS:screens.append((obj.get('id',''),obj.get('customClass') or obj.tag,control(obj),[]))
    return screens

def rename(source,ident,title):
    # Preserve original formatting and all unrelated XML via a targeted attribute edit.
    import re, html
    if not ident:raise ValueError('Missing object ID')
    root=ET.fromstring(source); matches=[e for e in root.iter() if e.get('id')==ident]
    if len(matches)!=1:raise ValueError('Object ID is not unique')
    e=matches[0]; key={'label':'text','textField':'placeholder','textView':'text'}.get(e.tag)
    if not key:raise ValueError('Only label, text field and text view text edits are supported')
    pattern=r'<'+e.tag+r'\b[^>]*\bid\s*=\s*["\']'+re.escape(ident)+r'["\'][^>]*>'
    matches=list(re.finditer(pattern,source))
    if len(matches)!=1:raise ValueError('Could not locate unique source tag')
    m=matches[0];tag=m.group(); value=html.escape(title,quote=True)
    attr=r'\b'+key+r'\s*=\s*(["\'])(.*?)\1'
    if re.search(attr,tag,re.S):tag=re.sub(attr,lambda _:key+'="'+value+'"',tag,count=1,flags=re.S)
    else:tag=tag[:-2]+' '+key+'="'+value+'"/>' if tag.endswith('/>') else tag[:-1]+' '+key+'="'+value+'">'
    result=source[:m.start()]+tag+source[m.end():];parse(result);return result


def _document(source, ident):
    parse(source)
    root=ET.fromstring(source,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True,insert_pis=True)))
    matches=[e for e in root.iter() if e.get('id')==ident]
    if not ident or len(matches)!=1 or matches[0].tag not in KINDS:
        raise ValueError('Select a uniquely identified control')
    return root,matches[0]


def resize(source, ident, frame):
    import math
    root,e=_document(source,ident)
    if len(frame)!=4 or not all(math.isfinite(v) for v in frame) or min(frame[2:])<=0:
        raise ValueError('Enter finite coordinates and positive dimensions')
    rect=e.find('rect[@key="frame"]')
    if rect is None:raise ValueError('Control has no saved frame')
    for k,v in zip(('x','y','width','height'),frame):rect.set(k,format(v,'.12g'))
    return ET.tostring(root,encoding='unicode')


def remove_control(source, ident):
    root,e=_document(source,ident)
    parent=next((p for p in root.iter() if e in list(p)),None)
    if parent is None or parent.tag!='subviews':raise ValueError('Only nested controls can be removed')
    subtree=set(e.iter()); ids={n.get('id') for n in subtree if n.get('id')}
    refs=[]
    for n in root.iter():
        if n in subtree:continue
        for k,v in n.attrib.items():
            if k!='id' and v in ids:refs.append(f'{n.tag}: {k}={v}')
    if refs:raise ValueError('External XML references must be resolved first: '+', '.join(refs))
    parent.remove(e)
    return ET.tostring(root,encoding='unicode')


def constraints(source, ident):
    """List constraints referencing the selected control, including owner-only dimensions."""
    import math
    parse(source)
    root=ET.fromstring(source)
    if not ident or sum(e.get('id')==ident for e in root.iter())!=1:raise ValueError('Select a uniquely identified control')
    result=[]
    for owner in root.iter():
        for c in owner.findall('./constraints/constraint'):
            first=c.get('firstItem') or owner.get('id');second=c.get('secondItem')
            if ident not in (first,second):continue
            try:constant=float(c.get('constant','0'));priority=float(c.get('priority','1000'))
            except ValueError:continue
            if not math.isfinite(constant) or not math.isfinite(priority):continue
            result.append(dict(id=c.get('id',''),first=first,first_attribute=c.get('firstAttribute',''),second=second,second_attribute=c.get('secondAttribute',''),relation=c.get('relation','equal'),multiplier=c.get('multiplier','1'),constant=constant,priority=priority))
    return result


def edit_constraint(source, ident, *, constant, priority, relation=None, multiplier=None):
    """Edit selected literal constraint attributes; retain formatting and all unrelated XML."""
    import math,re
    parse(source)
    root=ET.fromstring(source)
    matches=[e for e in root.iter() if e.get('id')==ident]
    if not ident or len(matches)!=1 or matches[0].tag!='constraint':raise ValueError('Constraint ID must be unique')
    if not math.isfinite(constant) or not math.isfinite(priority) or not 1<=priority<=1000:raise ValueError('Invalid constant or priority (1–1000)')
    if relation is not None and relation not in ('equal','lessThanOrEqual','greaterThanOrEqual'):
        raise ValueError('Unsupported constraint relation')
    if multiplier is not None:
        multiplier=str(multiplier).strip()
        try:
            parts=multiplier.split(':')
            if len(parts) not in (1,2):raise ValueError()
            numbers=[float(x) for x in parts]
            if not all(math.isfinite(x) and x>0 for x in numbers):raise ValueError()
            ratio=numbers[0]/numbers[1] if len(numbers)==2 else numbers[0]
            if not math.isfinite(ratio) or ratio<=0:raise ValueError()
        except (ValueError,ZeroDivisionError,OverflowError):raise ValueError('Multiplier must be a positive finite number or ratio')
        if not matches[0].get('secondItem') and ratio!=1:raise ValueError('Multiplier requires a second item')
        multiplier=format(ratio,'.15g')
    # Ignore comments and other markup; quoted values may contain greater-than signs.
    pattern=r'<!--.*?-->|<\?.*?\?>|<constraint\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>'
    tags=[]
    for m in re.finditer(pattern,source,re.S):
        if not m.group().startswith('<constraint'):continue
        try:e=ET.fromstring(m.group() if m.group().endswith('/>') else m.group()+'</constraint>')
        except ET.ParseError:continue
        if e.get('id')==ident:tags.append(m)
    if len(tags)!=1:raise ValueError('Could not locate unique constraint source tag')
    m=tags[0];tag=m.group()
    changes=[('constant',format(constant,'.12g')),('priority',format(priority,'.12g'))]
    if relation is not None:changes.append(('relation',relation))
    if multiplier is not None:changes.append(('multiplier',multiplier))
    for key,raw in changes:
        pat=r'(?<=\s)'+key+r'\s*=\s*(["\'])(.*?)\1'
        if re.search(pat,tag,re.S):tag=re.sub(pat,lambda _:key+'="'+raw+'"',tag,count=1,flags=re.S)
        else:tag=tag[:-2]+' '+key+'="'+raw+'"/>' if tag.endswith('/>') else tag[:-1]+' '+key+'="'+raw+'">'
    result=source[:m.start()]+tag+source[m.end():];parse(result)
    return result


def add_constraint(source, ident, attribute, *, second=None, second_attribute=None, constant=0):
    """Create a required equality for a direct child, its parent or sibling."""
    import math, uuid
    root, first = _document(source, ident)
    parents = {child: parent for parent in root.iter() for child in parent}
    group = parents.get(first)
    owner = parents.get(group)
    if group is None or group.tag != 'subviews' or owner is None or owner.tag not in KINDS:
        raise ValueError('Select a nested control')
    axes = {'leading':0,'trailing':0,'left':0,'right':0,'centerX':0,'top':1,'bottom':1,'centerY':1,'width':2,'height':3}
    if attribute not in axes or not math.isfinite(constant):raise ValueError('Invalid attribute or constant')
    attrs = {'firstItem':ident,'firstAttribute':attribute,'constant':format(constant,'.12g')}
    if second:
        matches = [e for e in root.iter() if e.get('id') == second]
        if len(matches)!=1 or matches[0] is first or (matches[0] is not owner and matches[0] not in list(group)) or matches[0].tag not in KINDS:
            raise ValueError('Second item must be the parent or a sibling control')
        if second_attribute not in axes or not (axes[attribute]==axes[second_attribute] or axes[attribute]>=2 and axes[second_attribute]>=2):raise ValueError('Incompatible constraint attributes')
        attrs.update(secondItem=second,secondAttribute=second_attribute)
    else:
        if attribute not in ('width','height') or constant<0:raise ValueError('A standalone constraint requires a nonnegative width or height')
        owner=first;attrs.pop('firstItem')
    ids={e.get('id') for e in root.iter()};newid=str(uuid.uuid4())
    while newid in ids:newid=str(uuid.uuid4())
    attrs['id']=newid
    existing=owner.findall('constraints')
    if len(existing)>1:raise ValueError('Ambiguous constraint container')
    container=existing[0] if existing else ET.SubElement(owner,'constraints')
    ET.SubElement(container,'constraint',attrs)
    first.set('translatesAutoresizingMaskIntoConstraints','NO')
    result=ET.tostring(root,encoding='unicode');parse(result);return result


def remove_constraint(source, ident):
    """Remove a uniquely identified constraint, rejecting external references."""
    parse(source)
    root=ET.fromstring(source,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True,insert_pis=True)))
    matches=[e for e in root.iter() if e.get('id')==ident]
    if not ident or len(matches)!=1 or matches[0].tag!='constraint':raise ValueError('Select a unique constraint')
    target=matches[0];subtree=set(target.iter())
    if any(v==ident for e in root.iter() if e not in subtree for k,v in e.attrib.items() if k!='id'):
        raise ValueError('External XML references must be resolved first')
    parent=next((p for p in root.iter() if target in list(p)),None)
    if parent is None or parent.tag!='constraints':raise ValueError('Unsupported constraint container')
    parent.remove(target)
    result=ET.tostring(root,encoding='unicode');parse(result);return result


def navigation_options(source, links):
    """Enumerate static destinations, including tabs in relationship order.
    Reject ambiguous IDs and cyclic controller relationships; no code execution.
    """
    screens=parse(source); xml=ET.fromstring(source)
    def resolve(ident, seen):
        if not ident or ident in seen:raise ValueError('Cyclic or missing destination')
        matches=[i for i,s in enumerate(screens) if s[0]==ident]
        nodes=[e for e in xml.iter() if e.get('id')==ident]
        if len(matches)!=1 or len(nodes)!=1:raise ValueError('Missing or ambiguous destination: '+ident)
        index=matches[0]; node=nodes[0]
        if screens[index][2] is not None:return [(screens[index][1],index)]
        relationships={'navigationController':'rootViewController','tabBarController':'viewControllers'}
        relationship=relationships.get(node.tag)
        if not relationship:raise ValueError('Unsupported container: '+node.tag)
        children=[e.get('destination') for e in node.findall('./connections/segue') if e.get('kind')=='relationship' and e.get('relationship')==relationship]
        if not children or (node.tag=='navigationController' and len(children)!=1):raise ValueError('Invalid controller relationships')
        result=[]
        for child in children:
            options=resolve(child,seen|{ident})
            child_node=next(e for e in xml.iter() if e.get('id')==child)
            tab=child_node.find('tabBarItem')
            for label,target in options:
                result.append(((tab.get('title') or label) if tab is not None else label,target))
        return result
    result=[]
    for ident,kind in links:
        if kind not in ('show','showDetail','presentation','modal','push','relationship','popoverPresentation'):
            raise ValueError('Unsupported segue kind: '+kind)
        result.extend((f'{kind}: {label}',target) for label,target in resolve(ident,set()))
    if not result:raise ValueError('No static segue available')
    return result


def navigation_target(source, links):
    if len(links)!=1:raise ValueError('Select a control or controller with exactly one segue.')
    options=navigation_options(source,links)
    if len(options)!=1:raise ValueError('Destination has multiple screens; select one explicitly.')
    return options[0][1]


def initial_screen(source):
    """Resolve a declared container to its first static visible destination.

    If its relationships are unsupported, retain the container for inspection.
    """
    screens=parse(source)
    if not screens:return None
    initial=ET.fromstring(source).get('initialViewController')
    index=next((i for i,s in enumerate(screens) if s[0]==initial),0)
    if screens[index][2] is None and screens[index][0]:
        try:return navigation_options(source,[(screens[index][0],'relationship')])[0][1]
        except ValueError:pass
    return index
