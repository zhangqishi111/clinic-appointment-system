from pathlib import Path
import tempfile,subprocess as sp,sys,os,time,socket,secrets
from contextlib import ExitStack
# Windows-only test launcher. Dependencies and database executables are external.
front=Path(__file__).resolve().parents[1]
repo=front.parent
back=repo/'backend'
base=Path(os.environ.get('CLINIC_TEST_HOME',repo.parent/'.clinic-local')).resolve()
base.mkdir(parents=True,exist_ok=True)
(base/'tmp').mkdir(exist_ok=True)
os.environ.update(TEMP=str(base/'tmp'),TMP=str(base/'tmp'),TMPDIR=str(base/'tmp'))
py=back/'.venv/Scripts/python.exe'
mysql=Path(os.environ.get('MYSQL_BIN','D:/MySQL/bin'))
node=Path(os.environ.get('NODE_EXE',base/'node/node.exe'))
mongo=Path(os.environ.get('MONGOD_EXE',base/'mongodb/bin/mongod.exe'))
for exe in (py,mysql/'mysql.exe',mysql/'mysqld.exe',mongo,node):
    if not exe.is_file():raise FileNotFoundError(exe)
for port in (23306,27037,15002,15173):
    with socket.socket() as s:s.bind(('127.0.0.1',port))
os.environ.update(MYSQL_PORT='23306',MYSQL_HOST='127.0.0.1',MYSQL_DATABASE='clinic_lab',MYSQL_USER='root',MYSQL_PASSWORD=secrets.token_hex(18),DEMO_AUTH='1',DEMO_PASSWORD=secrets.token_hex(18),SECRET_KEY=secrets.token_hex(),SESSION_COOKIE_SECURE='0',MONGODB_URI='mongodb://127.0.0.1:27037',MONGODB_DATABASE='clinic_lab',PYTHONDONTWRITEBYTECODE='1')
def start(args,cwd,port):
    p=sp.Popen(args,cwd=cwd,stdout=log,stderr=log)
    def end():
        if p.poll() is None:p.terminate();p.wait(10)
    stack.callback(end)
    for _ in range(150):
        if p.poll()!=None:raise RuntimeError('exit '+str(port))
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=.15):return p
        except OSError:time.sleep(.2)
    raise RuntimeError(port)
with ExitStack() as stack:
    log=stack.enter_context((base/'lab.log').open('w',encoding='utf8'))
    tmp=Path(stack.enter_context(tempfile.TemporaryDirectory(dir=base/'tmp',ignore_cleanup_errors=True)))
    (tmp/'root.cnf').write_text('[client]\nuser=root\npassword='+os.environ['MYSQL_PASSWORD']+'\n')
    (tmp/'first.sql').write_text("ALTER USER 'root'@'localhost' IDENTIFIED BY '"+os.environ['MYSQL_PASSWORD']+"';\n")
    args=[mysql/'mysqld.exe','--no-defaults','--basedir='+str(mysql.parent),'--datadir=./data','--console']
    sp.run(args+['--initialize-insecure'],cwd=tmp,check=True,stderr=log)
    db=start(args+['--port=23306','--bind-address=127.0.0.1','--mysqlx=OFF','--init-file=../first.sql','--innodb-buffer-pool-size=64M'],tmp,23306)
    def sql(s):
        sp.run([mysql/'mysql.exe','--defaults-file=root.cnf','--default-character-set=utf8mb4','-h127.0.0.1','-P23306'],input=s.encode(),cwd=tmp,check=True)
    stack.callback(lambda:(sql('SHUTDOWN'),db.wait(20)))
    sql('CREATE DATABASE clinic_lab CHARACTER SET utf8mb4;USE clinic_lab;\n'+'\n'.join((back/'sql'/n).read_text(encoding='utf8') for n in ('schema.sql','seed.sql')))
    # Existing deployments may apply the migration repeatedly.
    sql('USE clinic_lab;\n'+(back/'sql/registration.sql').read_text(encoding='utf8'))
    sp.run([py,'-m','unittest','discover','-s','tests'],cwd=back,check=True,
           env={**os.environ,'CLINIC_RUN_MYSQL_TESTS':'1'})
    (tmp/'mongo').mkdir()
    m=start([mongo,'--dbpath','mongo','--port','27037','--bind_ip','127.0.0.1','--logpath','mongo.log'],tmp,27037)
    stack.callback(lambda:(sp.run([py,'-c',"import pymongo\ntry:pymongo.MongoClient('mongodb://127.0.0.1:27037').admin.command('shutdown')\nexcept pymongo.errors.AutoReconnect:pass"],cwd=back),m.wait(30)))
    sp.run([py,'-m','flask','--app','app','visits','init-db'],cwd=back,check=True)
    start([py,'-m','flask','--app','app','run','--port','15002','--no-reload'],back,15002)
    start([node,'--input-type=module','-e',"import {createServer} from 'vite';const s=await createServer({server:{port:15173,proxy:{'/api':'http://127.0.0.1:15002'}}});await s.listen()"],front,15173)
    print('READY',flush=True)
    os.environ['CLINIC_E2E_URL']='http://127.0.0.1:15173'
    os.environ['CLINIC_E2E_OUTPUT']=str(base/'screens')
    sp.run([sys.executable,'-B','-u','tests/e2e.py'],cwd=front,check=True)
