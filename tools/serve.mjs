// Lokalny serwer gry: npm start [port] [folder]
import {networkInterfaces} from 'os'; import {createServer} from 'http'; import {createReadStream} from 'fs'; import {stat} from 'fs/promises'; import {extname, join, resolve, sep} from 'path'; import {fileURLToPath} from 'url';
const port = +(process.argv[2] || 8777), root = resolve(fileURLToPath(import.meta.url), '../..', process.argv[3] || 'game');
const T = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.glb': 'model/gltf-binary', '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.md': 'text/plain; charset=utf-8'};
createServer(async (q, r) => {
  try {
    const p = join(root, decodeURIComponent(q.url.split('?')[0]).replace(/\/$/, '/index.html')); if (!p.startsWith(root + sep)) throw 0;
    const s = await stat(p); if (!s.isFile()) throw 0;
    r.writeHead(200, {'content-type': T[extname(p)] || 'application/octet-stream', 'content-length': s.size, 'cache-control': 'no-cache'}); createReadStream(p).on('error', () => r.destroy()).pipe(r);
  } catch { r.writeHead(404).end(); }
}).listen(port, process.argv[4] === 'telefon' ? '0.0.0.0' : '127.0.0.1', () => {
  console.log(`Raków: http://localhost:${port}/`);
  // npm run telefon: gra widoczna w domowym Wi-Fi (tylko gdy ktoś to świadomie uruchomi)
  if (process.argv[4] === 'telefon') for (const l of Object.values(networkInterfaces()).flat()) if (l.family === 'IPv4' && !l.internal) console.log(`Na telefonie w tym samym Wi-Fi: http://${l.address}:${port}/`);
});
