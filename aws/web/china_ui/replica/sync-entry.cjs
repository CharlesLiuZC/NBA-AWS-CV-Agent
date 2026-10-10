const fs = require('node:fs');
const path = require('node:path');
// Keep both the project home and the independent reference page available.
const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
fs.writeFileSync(path.join(__dirname,'../index.html'),html.replace('<head>','<head>\n  <base href="./replica/">'));
