const http = require('node:http');

const PORT = Number(process.env.PORT) || 3000;
const HOST = process.env.HOST || '0.0.0.0';

http.createServer((_req, res) => {
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
  res.end('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Devourment 3BA Garment Inspection</title></head><body style="margin:0;background:#000;min-height:100vh"></body></html>');
}).listen(PORT, HOST, () => {
  console.log(`Listening on http://${HOST}:${PORT}`);
});
