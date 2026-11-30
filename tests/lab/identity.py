"""Observe exact checked-out and installed synthetic experiment subject."""
import hashlib, json, os, subprocess, zipfile
from pathlib import Path

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

lab = Path(os.environ['BRC_LAB_DIR'])
wp = Path(os.environ['BRC_WP_PATH'])
head, tree = git('rev-parse','HEAD'), git('rev-parse','HEAD^{tree}')
event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
require(os.environ['GITHUB_EVENT_NAME']=='push' and os.environ['GITHUB_REPOSITORY']=='rezahh107/GF-Bulk-Rename-Counter' and os.environ['GITHUB_WORKFLOW']=='Focused WordPress engineering laboratory' and os.environ['GITHUB_JOB']=='focused' and event['after']==head==os.environ['GITHUB_SHA'] and event['ref']==os.environ['GITHUB_REF'] and event['ref'].startswith('refs/heads/experiment/gfbrc-'), 'focused identity mismatch')
require(lab==Path('/tmp/brc-lab') and wp==Path('/tmp/brc-wordpress') and not git('status','--porcelain','--untracked-files=no'), 'unexpected checkout or lab')
package = Path(os.environ['BRC_TARGET_ZIP'])
plugin = wp/'wp-content/plugins'
with zipfile.ZipFile(package) as z:
    names = [x for x in z.infolist() if not x.is_dir()]
    require(bool(names) and z.testzip() is None, 'invalid package')
    for x in names:
        p = plugin/x.filename
        require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(plugin/'gf-bulk-rename-counter') and p.read_bytes()==z.read(x), 'installed package differs')
wpcli = ['php',os.environ['BRC_WP_CLI'],'--path='+str(wp),'--quiet']
def cmd(*args):
    return subprocess.check_output(wpcli+list(args),text=True).strip()
versions = {'wordpress':cmd('core','version'),'php':subprocess.check_output(['php','-r','echo PHP_VERSION;'],text=True),'gravity_forms':cmd('plugin','get','gravityforms','--field=version'),'bulk_download':cmd('plugin','get','bulk-download-for-gravity-forms','--field=version'),'mariadb':cmd('eval','global $wpdb; echo $wpdb->get_var("SELECT VERSION()");')}
require(versions['wordpress']=='6.8.3' and versions['php']=='8.2.35' and versions['gravity_forms']=='3.1.1.1' and versions['bulk_download']=='4.2.0' and versions['mariadb'].split('-')[0]=='11.4.8','runtime mismatch')
for slug in ('gravityforms','bulk-download-for-gravity-forms','gf-bulk-rename-counter'):
    require(cmd('plugin','get',slug,'--field=status')=='active','plugin inactive')
data={'classification':'FOCUSED_EXPERIMENT_NOT_FORMAL','repository':os.environ['GITHUB_REPOSITORY'],'event':'push','ref':event['ref'],'head':head,'tree':tree,'run':os.environ['GITHUB_RUN_ID'],'attempt':os.environ['GITHUB_RUN_ATTEMPT'],'workflow':os.environ['GITHUB_WORKFLOW'],'job':os.environ['GITHUB_JOB'],'scenario_sha256':sha(Path('tests/lab/scenario.sh')),'package_sha256':sha(package),'installed_members':len(names),'versions':versions,'gf_package_sha256':sha(Path('/tmp/brc-gravityforms.zip')),'bulk_package_sha256':sha(Path('/tmp/brc-bulk-download.zip'))}
(lab/'focused-identity.json').write_text(json.dumps(data,sort_keys=True)+'\n')
