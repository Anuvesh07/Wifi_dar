import React, {useEffect, useRef, useState} from 'react'
import Plotly from 'plotly.js-cartesian-dist-min'
import {Activity, Grid3x3, Pause, Play} from 'lucide-react'

const ticks = seconds => Array.from({length:7}, (_,i) => (i-6)*seconds/6)
const margins = {l:38, r:19, t:10, b:30}
const text = {family:'IBM Plex Mono, monospace',size:11,color:'#93a2bd'}
const axis = {fixedrange:true,gridcolor:'#262f41',zeroline:false,tickfont:text,ticklen:5,tickcolor:'transparent'}
const colorStops = [[0,'#131833'],[.25,'#35318c'],[.44,'#5952da'],[.61,'#318cec'],[.78,'#21cbce'],[1,'#a0facb']]

function Plot({points, seconds, heat, end}) {
  const ref = useRef(null)
  useEffect(()=>{
    const node = ref.current
    const resize = new ResizeObserver(()=>{if(node.data) Plotly.Plots.resize(node)})
    resize.observe(node)
    return ()=>{resize.disconnect();Plotly.purge(node)}
  },[])
  useEffect(()=>{
    const data = points.filter(p=>p.t >= end-seconds && p.t<=end)
    const x=[], y=[]
    let previous
    for(const p of data){
      if(previous && p.t-previous.t>.5){
        x.push((previous.t+p.t)/2-end)
        y.push(null)
      }
      x.push(p.t-end)
      y.push(p.a)
      previous=p
    }
    const traces = []
    if (heat) {
      // Bucket by clock time so missing packets leave visible blank columns.
      const width= Math.min(seconds*10,400)
      const columns=Array.from({length:width},()=>null)
      for(const p of data) columns[Math.min(width-1,Math.floor((p.t-end+seconds)*width/seconds))]=p.bins
      const z=Array.from({length:62},(_,i)=>columns.map(c=>c?.[i]??null))
      const peak=Math.max(1,...y.filter(Number.isFinite))
      traces.push({type:'heatmap',z, x0:-seconds+seconds/width/2,dx:seconds/width,y0:2,dy:1,
        showscale:false,colorscale:colorStops,zmin:peak*.26,zmax:peak*1.15,
        hoverongaps:false,hovertemplate:'Bin %{y} · %{z:.1f} a.u.<br>%{x:.1f} s<extra></extra>'})
    } else {
      traces.push({type:'scatter',x,y,mode:'lines',line:{color:'#54ebcf',width:1.85},
        fill:'tozeroy',fillgradient:{type:'vertical',colorscale:[[0,'rgba(69,229,198,.01)'],[1,'rgba(69,229,198,.32)']]},
        hovertemplate:'%{y:.2f} a.u. · %{x:.1f} s<extra></extra>'})
      if(x.length && x.at(-1)>-.5) for (const size of [15,7]) traces.push({
        type:'scatter',mode:'markers',x:x.slice(-1),y:y.slice(-1),
        marker:{size,color:size===7?'#76ffe1':'rgba(79,245,205,.18)'},cliponaxis:false,hoverinfo:'skip'})
    }
    const values=y.filter(Number.isFinite)
    const low=values.length? Math.min(...values):0, high=values.length? Math.max(...values):40
    const pad=Math.max(2,(high-low)*.18)
    const times=ticks(seconds)
    const layout={autosize:true, margin:margins,showlegend:false,paper_bgcolor:'transparent',plot_bgcolor:'transparent',
      hoverlabel:{bgcolor:'#202a3d',font:{...text,color:'white'},bordercolor:'#50617d'},
      xaxis:{...axis,range:[-seconds,0],tickvals:times,ticktext:times.map(t=>t===0?'0s':t+'s')},
      yaxis:heat?{...axis,range:[1.5,63.5],tickvals:[2,16,32,48,63],showgrid:false}:
        {...axis,range:[Math.max(0,low-pad),high+pad],nticks:6}}
    Plotly.react(ref.current,traces,layout,{displayModeBar:false,responsive:true,displaylogo:false})
  },[points,seconds,heat,end])
  return <div className={heat?'plot heat':'plot'} ref={ref} role="img" aria-label={heat?'CSI amplitude by subcarrier over time':'Mean CSI amplitude over time'}/>
}

export default function Signals({feed}) {
  const [seconds,setSeconds]=useState(30)
  const [freeze,setFreeze]=useState(null)
  const paused=freeze!==null
  const {points,time}=freeze||feed
  return <div className="plots">
    <section className="panel">
      <div className="row chartHead">
        <h2><Activity className="mint"/>CSI amplitude</h2>
        <div className="actions compact">
          <div className="segment">{[12,30,60].map(n=><button key={n} aria-pressed={seconds===n} onClick={()=>setSeconds(n)}>{n}s</button>)}</div>
          <button className="icon small" title={paused?'Resume graphs':'Pause graphs'} aria-label={paused?'Resume graphs':'Pause graphs'} onClick={()=>setFreeze(paused?null:feed)}>{paused?<Play/>:<Pause/>}</button>
        </div>
      </div>
      <div className="caption"><span className="trace"/>Mean amplitude (a.u.) {paused&&<b className="amber">Paused</b>}</div>
      <Plot points={points} seconds={seconds} end={time}/>
    </section>
    <section className="panel">
      <div className="row chartHead"><h2><Grid3x3 className="violet"/>Subcarrier heatmap</h2>
        <div className="scale">Low <i/> High</div>
      </div>
      <Plot points={points} seconds={seconds} end={time} heat/>
    </section>
  </div>
}
