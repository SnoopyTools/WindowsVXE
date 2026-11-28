import re
from feature_engine import binding_destinations

def screen_links(files,symbols,end_group):
    screens=[s for s in symbols if s[0]=='screen']; names={s[1] for s in screens}; edges=[]
    for _,name,p,offset,line in screens:
        source,m=files[p]; start=m.find('{',offset); end=end_group(m,start) if start>=0 else None
        if not end:continue
        fragment=m[start:end]
        for match in re.finditer(r'\bNavigationLink\s*\(',fragment):
            a=start+match.end()-1; b=end_group(m,a)
            if not b:continue
            k=b
            while k<end and m[k].isspace():k+=1
            if k<end and m[k]=='{': b=end_group(m,k) or b
            for dest in sorted(names & set(re.findall(r'\b(\w+)\s*\(',m[a:b]))):
                if dest!=name:edges.append((name,dest,'NavigationLink',p,m.count('\n',0,a)+1))
        for state,dest in binding_destinations(source[start:end],fragment):
            if dest in names:edges.append((name,dest,'Modal binding: '+state,p,line))
    return screens,edges
