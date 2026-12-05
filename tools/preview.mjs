// Local preview of the production frontend, with the Django development API.
import http from 'node:http';
import {readFile,stat} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../frontend/dist');
const mime={'.html':'text/html','.js':'text/javascript','.css':'text/css','.woff2':'font/woff2','.svg':'image/svg+xml'};
const server=http.createServer(async(req,res)=>{
 if(req.url.startsWith('/api/')||req.url.startsWith('/admin/')||req.url.startsWith('/static/')){
  const upstream=http.request({hostname:'127.0.0.1',port:8000,path:req.url,method:req.method,headers:req.headers},response=>{res.writeHead(response.statusCode,response.headers);response.pipe(res)});
  upstream.on('error',()=>{res.writeHead(502,{'Content-Type':'application/json'});res.end(JSON.stringify({detail:'Start the local Django API on port 8000.'}))});
  req.pipe(upstream);return;
 }
 try{
  const requested=new URL(req.url,'http://localhost').pathname;
  let file=path.resolve(root,'.'+decodeURIComponent(requested));
  if(!file.startsWith(root+path.sep)){file=path.join(root,'index.html')}
  if(!(await stat(file).catch(()=>null))?.isFile())file=path.join(root,'index.html');
  const body=await readFile(file);res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store'});res.end(body);
 }catch{res.writeHead(404);res.end('Build the frontend first.')}
});
server.listen(5173,'127.0.0.1',()=>process.stdout.write('ExaTest preview: http://localhost:5173\n'));
