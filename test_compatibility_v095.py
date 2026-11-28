"""Regression coverage for defects discovered during the compatibility audit."""
import io, json, os, zipfile
from pathlib import Path
import pytest
from source_buffer import normalized, replacement_bytes, save_buffer, checked_bytes
from workspace_store import atomic_write
from project_tools import working_copy, safe_extract, asset, portable_component
from analysis_engine import index_project, references
from source_tools import mask
from removal_engine import apply

@pytest.mark.parametrize('raw,expected', [(b'a\r\nb\r\n', b'c\r\nd\r\n'), (b'a\nb\n', b'c\nd\n'), (b'a\rb\r', b'c\rd\r')])
def test_preserve_line_endings(raw,expected):
    assert normalized(raw)=='a\nb\n'
    assert replacement_bytes(raw,'c\nd\n')==expected


def test_external_source_change_never_overwritten(tmp_path):
    p=tmp_path/'A.swift'; p.write_bytes(b'changed elsewhere')
    with pytest.raises(ValueError,match='changed outside'):save_buffer(p,tmp_path,b'original','new',atomic_write)
    assert p.read_bytes()==b'changed elsewhere'


def test_noop_save_preserves_mixed_bytes(tmp_path):
    p=tmp_path/'A.swift';raw=b'a\r\nb\n';p.write_bytes(raw)
    assert save_buffer(p,tmp_path,raw,'a\nb\n',atomic_write)==raw and p.read_bytes()==raw


def test_checked_bytes_rejects_outside_root(tmp_path):
    root=tmp_path/'root';root.mkdir();p=tmp_path/'A.swift';p.write_bytes(b'a')
    with pytest.raises(ValueError):checked_bytes(p,root)


def test_checked_bytes_rejects_symlink_parent(tmp_path):
    root=tmp_path/'root';root.mkdir();outside=tmp_path/'other';outside.mkdir();(outside/'A.swift').write_text('a')
    try:(root/'link').symlink_to(outside,target_is_directory=True)
    except OSError:pytest.skip('symlinks unavailable')
    with pytest.raises(ValueError):checked_bytes(root/'link'/'A.swift',root)


def test_edit_undo_preserves_crlf(tmp_path):
    p=tmp_path/'A.swift';raw=b'a\r\nb\r\n';p.write_bytes(raw)
    apply({p:('a\nb\n','c\nd\n')});assert p.read_bytes()==b'c\r\nd\r\n'
    apply({p:('c\nd\n','a\nb\n')});assert p.read_bytes()==raw


def test_undo_refuses_stale_post_edit_text(tmp_path):
    p=tmp_path/'A.swift';p.write_text('external')
    with pytest.raises(ValueError,match='Source changed'):apply({p:('expected edit','original')})
    assert p.read_text()=='external'


@pytest.mark.parametrize('name',['CONIN$.swift','CONOUT$.txt','foo:bar','AUX .swift','foo.','foo ','x\\y'])
def test_portable_names(name):
    assert not portable_component(name)
    z=io.BytesIO()
    info=zipfile.ZipInfo('placeholder');info.filename=name   # keep raw '\\' (Windows would rewrite it)
    with zipfile.ZipFile(z,'w') as f:f.writestr(info,'x')
    with zipfile.ZipFile(z) as f, pytest.raises(ValueError):safe_extract(f,Path('/not-used'))


@pytest.mark.skipif(os.name=='nt',reason='Windows cannot create the invalid filename fixture')
def test_folder_import_rejects_windows_reserved(tmp_path):
    source=tmp_path/'src';source.mkdir();(source/'CON.txt').write_text('x')
    out=tmp_path/'copies';out.mkdir()
    with pytest.raises(ValueError,match='Windows filename'):working_copy(source,out)
    assert not list(out.iterdir()) and (source/'CON.txt').read_text()=='x'


@pytest.mark.skipif(os.name=='nt',reason='case-sensitive source fixture')
def test_folder_import_rejects_case_collision(tmp_path):
    source=tmp_path/'src';source.mkdir();(source/'App.swift').touch();(source/'app.swift').touch()
    out=tmp_path/'copies';out.mkdir()
    with pytest.raises(ValueError,match='case-insensitive'):working_copy(source,out)
    assert not list(out.iterdir())


def test_recursive_copy_rejected(tmp_path):
    with pytest.raises(ValueError,match='into itself'):working_copy(tmp_path,tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('value',[[],None,{'images':[None,{'filename':123}]},{'images':'invalid'}])
def test_invalid_asset_metadata_is_nonfatal(tmp_path,value):
    d=tmp_path/'Logo.imageset';d.mkdir();(d/'Contents.json').write_text(json.dumps(value))
    assert asset(tmp_path,'Logo') is None


def test_lexical_index_locations_and_large_project(tmp_path):
    for i in range(25):
        p=tmp_path/f'File{i}.swift';p.write_text(f'// Fake struct No: View {{}}\nstruct Screen{i}: View {{\n var body: some View {{ Text("func fake()") }}\n}}\n'+''.join(f'func helper{j}() {{}}\n' for j in range(100)))
    files,symbols=index_project(tmp_path,mask)
    assert len(files)==25 and len(symbols)==2525
    assert sum(row[0]=='screen' and row[4]==2 for row in symbols)==25
    assert all(row[4]==5 for row in symbols if row[1]=='helper0')
    assert len(references(files,'helper0'))==25


def test_exact_undo_restores_mixed_line_endings_after_total_deletion(tmp_path):
    p=tmp_path/'A.swift';raw=b'a\r\nb\n';p.write_bytes(raw)
    saved=apply({p:('a\nb\n','')});assert p.read_bytes()==b''
    apply({p:('','a\nb\n')},exact={p:(saved[p][1],saved[p][0])})
    assert p.read_bytes()==raw


def test_exact_undo_refuses_line_ending_only_external_change(tmp_path):
    p=tmp_path/'A.swift';p.write_bytes(b'a\n')
    saved=apply({p:('a\n','b\n')});p.write_bytes(b'b\r\n')
    with pytest.raises(ValueError,match='bytes changed'):apply({p:('b\n','a\n')},exact={p:(saved[p][1],saved[p][0])})
    assert p.read_bytes()==b'b\r\n'
