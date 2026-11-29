// Usage: node shot.js <tweet_id> <highlight text or ""> <out.png> <box.json>
// Captures the real post through X's own embed at 3x (never upscaled later), transparent corners,
// and writes the highlight text's box (in output pixels) to box.json.
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const [id,needle,out,boxf]=process.argv.slice(2);
 const b=await chromium.launch();const p=await b.newPage({viewport:{width:550,height:900},deviceScaleFactor:3,colorScheme:'dark'});
 await p.goto(`https://platform.twitter.com/embed/Tweet.html?id=${id}&theme=dark&dnt=true`,{waitUntil:'networkidle',timeout:60000});
 await p.waitForTimeout(3000);
 await p.addStyleTag({content:'html,body{background:transparent!important}'});
 const el=await p.$('article'); if(!el){console.error('no post rendered for',id);process.exit(2);}
 const box=needle?await p.evaluate((needle)=>{const art=document.querySelector('article');const ab=art.getBoundingClientRect();
  const w=document.createTreeWalker(art,NodeFilter.SHOW_TEXT);let nd;while(nd=w.nextNode()){const i=nd.data.indexOf(needle);
   if(i>=0){const r=document.createRange();r.setStart(nd,i);r.setEnd(nd,i+needle.length);const rc=r.getClientRects()[0];
    return {x:rc.x-ab.x,y:rc.y-ab.y,w:rc.width,h:rc.height};}}return null;},needle):null;
 if(needle&&!box){console.error('highlight text not found in post:',needle);process.exit(3);}
 await el.screenshot({path:out,omitBackground:true});
 fs.writeFileSync(boxf,JSON.stringify(box?Object.fromEntries(Object.entries(box).map(([k,v])=>[k,Math.round(v*3)])):null));
 await b.close();})();
