// Shared by the live fan panel and the self-contained experiment replay.
// Times are Unix milliseconds. Currents are in mA. Only backend-confirmed alarms get a marker.
const fanClock = new Intl.DateTimeFormat("tr-TR", {
  timeZone: "Europe/Istanbul", hour: "2-digit", minute: "2-digit", second: "2-digit"
});
const fanNumber = new Intl.NumberFormat("tr-TR", {maximumFractionDigits: 2});
const scoreNumber = new Intl.NumberFormat("tr-TR", {minimumFractionDigits: 4, maximumFractionDigits: 4});

function drawFanChart(svg, points, band, detections, {from, to, zones = [], scale = points, threshold} = {}) {
  if (!points.length) {
    svg.innerHTML = "";
    return;
  }
  const isScore = Number.isFinite(threshold);
  const stroke = isScore ? "#5b4fbd" : "#087976";
  const width = Math.max(270, Math.round(svg.clientWidth || 900));
  const height = width < 580 ? 222 : 248;
  const left = 40, right = width - 28, top = 18, bottom = height - 34;
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const first = from ?? points[0][0], last = to ?? points[points.length - 1][0];
  const values = scale.map(p => p[1]);
  if (band) values.push(band.low, band.high);
  const low = isScore ? 0 : Math.max(0, Math.floor((Math.min(...values) - 6) / 10) * 10);
  const high = isScore ? 1 : Math.ceil((Math.max(...values) + 7) / 10) * 10;
  const x = t => first === last ? (left + right) / 2 :
    left + (t - first) * (right - left) / (last - first);
  const y = v => bottom - (v - low) * (bottom - top) / (high - low);
  const line = (a,b,c,d,color,dash = "none") =>
    `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${color}" stroke-dasharray="${dash}"/>`;
  const label = (a,b,s,align = "middle") =>
    `<text x="${a}" y="${b}" text-anchor="${align}" fill="#4e6474" font-size="12">${s}</text>`;
  let out = "";
  if (isScore) {
    out += `<rect x="${left}" width="${right-left}" y="${top}" height="${y(threshold)-top}" fill="#fff4e8"/>`;
  }
  if (band) {
    out += `<rect x="${left}" width="${right-left}" y="${y(band.high)}" height="${y(band.low)-y(band.high)}" fill="#e0f5ed"/>`;
  }
  for (const [start, end] of zones) {
    out += `<rect x="${x(start)}" width="${x(end)-x(start)}" y="${top}" height="${bottom-top}" fill="#ffb575" opacity="0.22"/>`;
  }
  const step = isScore ? 0.2 : Math.ceil((high - low) / 60) * 10;
  for (let v = low; v <= high; v += step) {
    out += line(left,y(v),right,y(v),"#d8e4e8") + label(left-8,y(v)+4,fanNumber.format(v),"end");
  }
  const ticks = first === last ? 0 : Math.min(6, Math.floor((width-60)/105), Math.max(1, Math.floor((last-first)/1000)));
  for (let i = 0; i <= ticks; i++) {
    const t = first + (last-first) * i / (ticks || 1);
    out += label(x(t),bottom+23,fanClock.format(t));
  }
  if (band) {
    for (const v of [band.low,band.high]) out += line(left,y(v),right,y(v),"#bd542c","6 4");
  }
  if (isScore) out += line(left,y(threshold),right,y(threshold),"#bd542c","6 4");
  let path = "", marks = "";
  const confirmed = new Set(detections);
  for (let i=0; i<points.length; i++) {
    const [t,v] = points[i];
    const gap = i === 0 || t - points[i-1][0] > (band?.gapMs ?? 1800);
    path += `${gap ? "M" : "L"}${x(t)} ${y(v)} `;
    const hit = confirmed.has(t);
    const radius = hit ? 6 : points.length > 60 ? 1.7 : 3.7;
    const value = isScore ? scoreNumber.format(v) : fanNumber.format(v) + " mA";
    const note = hit ? (isScore ? " · AI anomalisi" : " · Alarm doğrulandı") : "";
    const color = hit ? "#cc421e" : isScore && v > threshold ? "#be7200" : stroke;
    marks += `<circle cx="${x(t)}" cy="${y(v)}" r="${radius}" fill="${color}" stroke="white" stroke-width="${hit ? 2 : 0.7}"><title>${fanClock.format(t)} · ${value}${note}</title></circle>`;
  }
  svg.innerHTML = out + `<path d="${path}" stroke="${stroke}" stroke-width="2.6" stroke-linejoin="round" fill="none"/>` + marks;
}
