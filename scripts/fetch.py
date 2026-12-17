"""Public Threads posts only. No ambient credentials, browser or third-party service."""
import html.parser, json, os, re, subprocess, sys, tempfile
from pathlib import Path
from urllib.parse import urlsplit, urljoin, unquote

class Media(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.videos = {}, []
        self.inside = False
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta':
            self.meta[a.get('property')] = a.get('content','')
        if tag == 'video':
            self.inside = True
            self.videos.append(a.get('src'))
        if tag == 'source' and self.inside and not self.videos[-1]:
            self.videos[-1] = a.get('src')
    def handle_endtag(self, tag):
        if tag == 'video':
            self.inside = False

def check(url, cdn=False):
    p = urlsplit(url)
    host = p.hostname or ''
    if p.scheme != 'https' or p.netloc != host or '\\' in url or any(ord(c)<33 for c in url):
        raise ValueError('invalid URL')
    if cdn:
        if not re.fullmatch(r'[a-z0-9.-]+',host) or not host.endswith(('.cdninstagram.com','.fbcdn.net')):
            raise ValueError('unexpected media host')
    elif host not in ('threads.net','www.threads.net','threads.com','www.threads.com'):
        raise ValueError('unexpected post host')
    return p

def get(url, dest, cdn=False):
    for _ in range(5):
        check(url, cdn)
        r = subprocess.run(['curl','-q','-g','-s','--proto','=https','-A','Mozilla/5.0',
            '--connect-timeout','10','--max-time','150' if cdn else '30',
            '--max-filesize',str((300 if cdn else 8)*1024**2),'-o',str(dest),
            '-w','%{http_code} %{redirect_url}',url],capture_output=True,text=True)
        if r.returncode:
            raise ValueError('curl %d'%r.returncode)
        status, _, target = r.stdout.partition(' ')
        if status == '200':
            return url
        if status not in ('301','302','303','307','308') or not target:
            raise ValueError('HTTP '+status)
        url = urljoin(url,target)
    raise ValueError('redirect limit')

def read_page(url, folder):
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp)/'page'
        final = get(url,path)
        page = Media()
        page.feed(path.read_text(errors='replace'))
        return page,final

post = r'/@[\w.]+/post/[\w-]+'
def process(raw, folder, result):
    path = unquote(check(raw).path).rstrip('/')
    if not re.fullmatch(post+r'|/share/[\w-]+|/t/[\w-]+',path):
        raise ValueError('expected post or share link')
    page, final = read_page('https://www.threads.com'+path,folder)
    canonical = unquote(check(page.meta.get('og:url') or final).path).rstrip('/')
    if not re.fullmatch(post,canonical) or (re.fullmatch(post,path) and canonical.split('/')[-1]!=path.split('/')[-1]):
        raise ValueError('could not resolve post')
    url = 'https://www.threads.com'+canonical
    result.update(post=url,caption=page.meta.get('og:description','')[:4500])
    embed, end = read_page(url+'/embed',folder)
    if unquote(check(end).path).rstrip('/') != canonical+'/embed':
        raise ValueError('embed unavailable')
    links = list(dict.fromkeys(filter(None,embed.videos+page.videos)))
    if not links:
        result['status']='no accessible video source; media type unconfirmed'
        return
    result['clips']=[]
    for i,link in enumerate(links,1):
        clip = {'index':i}
        result['clips'].append(clip)
        try:
            video = folder/('%d.mp4'%i)
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                part = Path(tmp)/'clip'
                get(link,part,True)
                with part.open('rb') as f:
                    if b'ftyp' not in f.read(32):
                        raise ValueError('not MP4')
                part.rename(video)
            clip['file']=str(video)
            r=subprocess.run(['swift',str(Path(__file__).with_name('frames.swift')),str(video)],
                             timeout=120,capture_output=True,text=True)
            if r.returncode:
                raise ValueError('AVFoundation sampling failed')
            clip.update(json.loads(r.stdout))
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            clip['error']=str(e)[:120]

if __name__=='__main__':
    if len(sys.argv)<2:
        sys.exit('Usage: python3 fetch.py HTTPS_POST_URL [...]')
    os.umask(0o077)
    for n,raw in enumerate(sys.argv[1:],1):
        folder=Path(tempfile.mkdtemp(prefix='threads-clip-'))
        result={'input':n,'folder':str(folder)}
        try:
            process(raw,folder,result)
        except (ValueError,OSError) as e:
            result['error']=str(e)[:120]
        print(json.dumps(result,ensure_ascii=False),flush=True)
