function draw(ctx,w,h,lines){
  const L=64,R=w-20,T=22,B=h-30,aw=R-L,bh=B-T;
  let mn=Infinity,mx=-Infinity;
  for(const l of lines)for(const v of l.data)if(v!=null){if(v<mn)mn=v;if(mx<v)mx=v;}
  if(!isFinite(mn)){mn=0;mx=1;}
  if(mn===mx){mn-=1;mx+=1;}
  const pad=(mx-mn)*0.05;mn-=pad;mx+=pad;
  const n=lines[0]?lines[0].data.length:0;
  const x=i=>n>1?L+aw*i/(n-1):L+aw/2;
  const y=v=>B-bh*(v-mn)/(mx-mn);
  ctx.save();
  ctx.lineWidth=1;ctx.strokeStyle="#ddd";
  for(let k=0;k<=4;k++){
    const py=T+bh*k/4;
    ctx.beginPath();ctx.moveTo(L,py);ctx.lineTo(R,py);ctx.stroke();
    ctx.fillStyle="#666";ctx.font="10px sans-serif";ctx.textAlign="right";ctx.textBaseline="middle";
    ctx.fillText(((mx-(mx-mn)*k/4)*100).toFixed(1)+"%",L-6,py);
  }
  if(mn<0&&mx>0){
    ctx.strokeStyle="#999";ctx.beginPath();ctx.moveTo(L,y(0));ctx.lineTo(R,y(0));ctx.stroke();
  }
  for(const l of lines){
    ctx.strokeStyle=l.color||"#000";ctx.lineWidth=1.5;
    ctx.beginPath();let pen=false;
    for(let i=0;i<l.data.length;i++){
      const v=l.data[i];
      if(v==null){pen=false;continue;}
      const px=x(i),py=y(v);
      if(pen)ctx.lineTo(px,py);else{ctx.moveTo(px,py);pen=true;}
    }
    ctx.stroke();
  }
  ctx.restore();
  return x;
}
function heat(months) {
  const years = [...new Set(Object.keys(months).filter(k=>/^\d{4}-\d{2}$/.test(k)).map(k => k.slice(0, 4)))].sort();
  const pct = v => (v * 100).toFixed(1) + '%';
  const cell = v => {
    if (v === undefined || v == null || isNaN(v)) return '<td>—</td>';
    const a = Math.min(1, Math.abs(v) / 0.1).toFixed(2);
    const c = v >= 0 ? `rgba(220,38,38,${a})` : `rgba(22,163,74,${a})`;
    return `<td style="background:${c};color:${a > 0.5 ? '#fff' : '#111'}">${pct(v)}</td>`;
  };
  let html = '<table border="1"><tr><th>年份</th>';
  for (let m = 1; m <= 12; m++) html += `<th>${m}月</th>`;
  html += '<th>年度收益</th></tr>';
  for (const y of years) {
    html += `<tr><td>${y}</td>`;
    let cum = 1, has = false;
    for (let m = 1; m <= 12; m++) {
      const key = `${y}-${String(m).padStart(2, '0')}`;
      const v = Object.prototype.hasOwnProperty.call(months, key) ? months[key] : undefined;
      if (v !== undefined && v !== null && !isNaN(v)) { cum *= 1 + v; has = true; }
      html += cell(v);
    }
    html += cell(has ? cum - 1 : undefined) + '</tr>';
  }
  return html + '</table>';
}
