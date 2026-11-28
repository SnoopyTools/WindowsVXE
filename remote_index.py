"""Export compiler index occurrences from a Swift/Xcode index store (read-only)."""
import ctypes as C
import json, hashlib, sys
from pathlib import Path

class StringRef(C.Structure):
    _fields_=[('data', C.c_void_p), ('length', C.c_size_t)]
    def text(self):return C.string_at(self.data,self.length).decode('utf-8','replace') if self.data else ''

def export_index(library, store_path, project):
    root=Path(project).resolve(); lib=C.CDLL(str(library)); P=C.c_void_p; U=C.c_uint; B=C.c_bool
    CB=C.CFUNCTYPE(B,P,P); UNIT=C.CFUNCTYPE(B,P,StringRef)
    def bind(name,restype,*args):
        f=getattr(lib,'indexstore_'+name);f.restype=restype;f.argtypes=args;return f
    create=bind('store_create',P,C.c_char_p,C.POINTER(P)); dispose=bind('store_dispose',None,P)
    units=bind('store_units_apply_f',B,P,U,P,UNIT)
    ucreate=bind('unit_reader_create',P,P,C.c_char_p,C.POINTER(P)); udispose=bind('unit_reader_dispose',None,P)
    deps=bind('unit_reader_dependencies_apply_f',B,P,P,CB)
    kind=bind('unit_dependency_get_kind',C.c_int,P); filepath=bind('unit_dependency_get_filepath',StringRef,P); depname=bind('unit_dependency_get_name',StringRef,P)
    rcreate=bind('record_reader_create',P,P,C.c_char_p,C.POINTER(P)); rdispose=bind('record_reader_dispose',None,P)
    occurs=bind('record_reader_occurrences_apply_f',B,P,P,CB)
    symbol=bind('occurrence_get_symbol',P,P); roles=bind('occurrence_get_roles',C.c_uint64,P)
    name=bind('symbol_get_name',StringRef,P); usr=bind('symbol_get_usr',StringRef,P)
    loc=bind('occurrence_get_line_col',None,P,C.POINTER(U),C.POINTER(U))
    err=bind('error_get_description',C.c_char_p,P); errdispose=bind('error_dispose',None,P)
    def open_handle(fn,*args):
        e=P(); h=fn(*args,C.byref(e))
        if not h:
            msg=err(e).decode('utf-8','replace') if e else 'Unknown index error'
            if e:errdispose(e)
            raise RuntimeError(msg)
        return h
    store=open_handle(create,str(store_path).encode()); records=set(); rows=set(); errors=[]; hashes={}
    @UNIT
    def each_unit(_,unit):
        try:
            u=open_handle(ucreate,store,unit.text().encode())
            try:
                @CB
                def dep(_,d):
                    try:
                        if kind(d)==2:
                            p=Path(filepath(d).text()).resolve()
                            if p.is_relative_to(root) and p.is_file() and p.suffix.lower() in {'.swift','.m','.mm','.h','.c','.cpp'}:
                                records.add((depname(d).text(),p.relative_to(root).as_posix()))
                        return True
                    except Exception as e:errors.append(str(e));return False
                if not deps(u,None,dep):raise RuntimeError('Dependency enumeration failed')
            finally:udispose(u)
            return True
        except Exception as e:errors.append(str(e));return False
    try:
        if not units(store,0,None,each_unit):raise RuntimeError('; '.join(errors) or 'Unit enumeration failed')
        for rec,rel in sorted(records):
            r=open_handle(rcreate,store,rec.encode())
            try:
                @CB
                def occurrence(_,o):
                    try:
                        s=symbol(o); key=usr(s).text(); bits=roles(o); line=U(); col=U();loc(o,C.byref(line),C.byref(col))
                        if key and line.value and col.value and bits&7:rows.add((key,name(s).text(),rel,line.value,col.value,bits))
                        return True
                    except Exception as e:errors.append(str(e));return False
                if not occurs(r,None,occurrence):raise RuntimeError('; '.join(errors) or 'Occurrence enumeration failed')
            finally:rdispose(r)
            hashes[rel]=hashlib.sha256((root/rel).read_bytes()).hexdigest()
    finally:dispose(store)
    if not rows:raise RuntimeError('No project index occurrences found. Check scheme and index-store settings.')
    return {'version':1,'files':hashes,'occurrences':[dict(zip(('usr','name','file','line','column','roles'),r)) for r in sorted(rows)]}

if __name__=='__main__':
    if len(sys.argv)!=5:raise SystemExit('Usage: remote_index.py LIBRARY INDEX_STORE PROJECT OUTPUT')
    Path(sys.argv[4]).write_text(json.dumps(export_index(*sys.argv[1:4]),ensure_ascii=False),encoding='utf-8')
