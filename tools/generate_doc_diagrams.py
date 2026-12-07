from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
from html import escape
ink='#1d1614'; muted='#615955'; rule='#d9d3cf'; paper='#f8f4f1'; white='#fffdfc'; accent='#f18877'
def box(x,y,w,h,title,lines):
 text=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{white}" stroke="{rule}"/><text x="{x+18}" y="{y+30}" font-size="19" font-weight="600">{escape(title)}</text>'
 for i,line in enumerate(lines):text+=f'<text x="{x+18}" y="{y+59+i*23}" font-size="15" fill="{muted}">{escape(line)}</text>'
 return text
arrow=lambda x,y,xx,yy:f'<path d="M{x} {y} L{xx} {yy}" fill="none" stroke="{ink}" stroke-width="2" marker-end="url(#arrow)"/>'
def svg(name,title,desc,width,height,body):
 s=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc"><title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc><defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8" fill="{ink}"/></marker></defs><rect width="{width}" height="{height}" rx="12" fill="{paper}"/><g font-family="system-ui, sans-serif" fill="{ink}">{body}</g></svg>'
 (ROOT/'docs/assets'/f'{name}.svg').write_text(s)
body='<text x="28" y="40" font-size="24" font-weight="600">One assessment, connected records</text>'
for i,(title,lines) in enumerate([('Test',['Editable questions','and marking definitions']),('Delivery',['Frozen test version','and exam policies']),('Attempt',['Student work, timing','and submission']),('Review & results',['Teacher marking','and released feedback'])]):
 x=28+i*260;body+=box(x,72,232,120,title,lines)
 if i<3:body+=arrow(x+234,132,x+258,132)
body+='<text x="28" y="235" font-size="16">Rosters and accepted teacher sharing connect to each resource independently.</text>'
svg('lifecycle','Assessment lifecycle','Tests publish frozen delivery versions. Student attempts are graded and results released. Sharing and rosters have independent permissions.',1080,265,body)
body='<text x="28" y="40" font-size="24" font-weight="600">Save for later is a controlled continuation</text>'
for i,(title,lines)in enumerate([('Running',['Answers saved','during the exam']),('Saving',['Time freezes','20-second checkpoint']),('Saved & locked',['Teacher release','or scheduled availability']),('Resume',['Authenticate, then','choose Resume'])]):
 x=28+i*260;body+=box(x,75,232,125,title,lines)
 if i<3:body+=arrow(x+234,136,x+258,136)
body+='<text x="28" y="242" font-size="16">If the checkpoint fails, the server keeps acknowledged work and records the failure.</text><text x="28" y="271" font-size="16">Reentry: account credentials, long code, a one-use QR ticket, or a released six-digit code.</text>'
svg('recovery','Saved attempt and recovery flow','Running enters saving then saved and locked. A teacher releases the attempt and the student authenticates and explicitly resumes. Checkpoint failure retains acknowledged work.',1080,305,body)
body='<text x="28" y="40" font-size="24" font-weight="600">ExaTest service boundaries</text>'
body+=box(28,88,220,120,'Browsers',['Teacher workspace','Student exam / docs'])+box(315,88,220,120,'Caddy proxy',['HTTPS, static assets','and scoped headers'])+box(605,88,220,120,'Django web',['Session / SEB checks','and revisioned APIs'])
body+=arrow(250,146,308,146)+arrow(537,146,598,146)
body+=box(605,285,220,120,'PostgreSQL',['Attempts and grants','sessions / job state'])+box(315,285,220,120,'Deadline worker',['Expiry / checkpoints','grouped notifications'])+box(28,285,220,120,'Export worker',['PDF / ZIP / CSV','isolated renderer'])
body+=arrow(715,210,715,278)+arrow(537,345,598,345)
body+=f'<path d="M138 405 V430 H715 V410" fill="none" stroke="{ink}" stroke-width="2" marker-end="url(#arrow)"/>' 
body+='<text x="28" y="452" font-size="16">Only the proxy exposes public ports. Database and media volumes retain installation data.</text><text x="28" y="480" font-size="16">Documentation is static. Only documentation pages load the external Tawk.to support widget.</text>'
svg('architecture','ExaTest services','Browsers reach Caddy which serves static app/docs and proxies API requests to Django. Django, deadline and export workers use PostgreSQL. Only documentation loads Tawk.',860,510,body)
