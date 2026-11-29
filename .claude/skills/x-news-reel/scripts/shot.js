// Usage: node shot.js <tweet_id> '<JSON array of highlight texts>' <out.png> <boxes.json>
// Captures the real post through X's own embed at 3x (never upscaled later), transparent corners,
// and writes, for each highlight text, its rectangles (one per wrapped line, output pixels) to boxes.json.
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const [id,needlesJson,out,boxf]=process.argv.slice(2);
 let needles=[];try{needles=JSON.parse(needlesJson||'[]');}catch(e){needles=needlesJson?[needlesJson]:[];}
 const b=await chromium.launch();const p=await b.newPage({viewport:{width:550,height:900},deviceScaleFactor:3,colorScheme:'dark'});
 await p.goto(`https://platform.twitter.com/embed/Tweet.html?id=${id}&theme=dark&dnt=true`,{waitUntil:'networkidle',timeout:60000});
 await p.waitForTimeout(3000);
 await p.addStyleTag({content:'html,body{background:transparent!important}'});
 const el=await p.$('article'); if(!el){console.error('no post rendered for',id);process.exit(2);}
 const boxes=await p.evaluate((needles)=>{const art=document.querySelector('article');const ab=art.getBoundingClientRect();
  return needles.map(needle=>{const w=document.createTreeWalker(art,NodeFilter.SHOW_TEXT);let nd;
   while(nd=w.nextNode()){const i=nd.data.indexOf(needle);
    if(i>=0){const r=document.createRange();r.setStart(nd,i);r.setEnd(nd,i+needle.length);
     return Array.from(r.getClientRects()).map(rc=>({x:rc.x-ab.x,y:rc.y-ab.y,w:rc.width,h:rc.height}));}}
   return null;});},needles);
 const miss=needles.filter((n,i)=>!boxes[i]||!boxes[i].length);
 if(miss.length){console.error('highlight text not found in post:',JSON.stringify(miss));process.exit(3);}
 await el.screenshot({path:out,omitBackground:true});
 fs.writeFileSync(boxf,JSON.stringify(boxes.map(rs=>rs.map(r=>Object.fromEntries(Object.entries(r).map(([k,v])=>[k,Math.round(v*3)]))))));
 await b.close();})();
