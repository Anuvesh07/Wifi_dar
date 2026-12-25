import React,{useEffect,useRef} from 'react'

// Perspective view of the last 18 seconds. Each row samples a real frame.
// Break the surface on a lost interval instead of inventing readings.
export default function Field({points,time,offline}){
  const ref=useRef(null)
  useEffect(()=>{
    const el=ref.current
    const ctx=el.getContext('2d')
    const w=el.width,h=el.height
    ctx.clearRect(0,0,w,h)
    if(offline || !points.length)return
    const layers=el.clientWidth<270?16:el.clientWidth<470?28:42
    const rows=Array(layers)
    let max=1
    for(const p of points){
      const index=layers-1-Math.floor((time-p.t)*layers/18)
      if(index<0||index>=layers)continue
      rows[index]=p.bins
      max=Math.max(max,...p.bins)
    }
    const paper=getComputedStyle(el).getPropertyValue('--paper')
    ctx.lineJoin='round'
    ctx.lineWidth=layers===16?8:layers===28?5:3
    // Map bin number to distance across each trace, age to depth.
    rows.forEach((bins,j)=>{
      const depth=j/(layers-1)
      const y0=133+depth*215
      const offset=370-depth*341
      const x=i=>offset+i*14
      const height=i=>{
        const prev=bins[Math.max(0,i-1)],next=bins[Math.min(bins.length-1,i+1)]
        const z=(prev+2*bins[i]+next)/(4*max)
        return y0-131*z*Math.sin(Math.PI*i/(bins.length-1))**.65
      }
      ctx.beginPath()
      ctx.moveTo(x(0),height(0))
      for(let i=1;i<bins.length;i++)ctx.lineTo(x(i),height(i))
      ctx.strokeStyle=j>=layers-Math.ceil(layers/8)?'#e44b1a':'rgba(28,40,40,'+(.62+.34*depth)+')'
      ctx.stroke()
      ctx.lineTo(x(bins.length-1),y0+2)
      ctx.lineTo(x(0),y0+2)
      ctx.closePath()
      ctx.fillStyle=paper
      ctx.fill()
    })
  },[points,time,offline])
  return <div className="field" aria-hidden="true">
    <canvas width="1260" height="364" ref={ref}/>
  </div>
}
