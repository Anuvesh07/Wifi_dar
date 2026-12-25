import React,{useState,useEffect,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {ChevronLeft, ChevronRight, Settings2, Bell, BellOff, ChevronDown, ScanLine, Play,
  Footprints, CircleDashed, Wifi, Radio, Download, Trash2, FlaskConical,
  Cable, CircleAlert, Loader, Unplug, X, ShieldCheck,
  Square, History, Timer, ArrowRight, Check} from 'lucide-react'
import Signals from '../charts/Signal'
import Dialog from '../components/dialog'
import {gsap} from 'gsap'
import {useGSAP} from '@gsap/react'
import {ScrollTrigger} from 'gsap/ScrollTrigger'
import Field from './Field'
import './style.css'

gsap.registerPlugin(useGSAP,ScrollTrigger)

const clock=t=>new Date(t*1000).toLocaleTimeString('en-GB',{hour12:false})
const duration=t=>[Math.floor(t/60),Math.floor(t%60)].map(v=>String(Math.max(0,v)).padStart(2,'0')).join(':')
const tips={
  'Walking':'Complete 10 practice passes. For validation, record 20 new passes separately and note their start times.',
  'Sitting still':'Remain seated for 3 minutes.',
  'Hand movement':'Move your hands for 2 minutes.',
  'Fan running':'Leave the fan running for 3 minutes.',
  'Door movement':'Open and close the door 10 times.',
  'Doorway walk':'Walk near the doorway 10 times.',
  'Empty room validation':'Leave the room empty for 10 minutes.',
  'Continuous operation':'Leave the stream running for 60 minutes.'
}
const stateInfo={
  'Motion detected':[Footprints,'mint'],
  'No motion':[CircleDashed,'muted'],
  'Calibrating':[ScanLine,'blue'],
  'Interference':[Radio,'amber'],
  'Uncertain':[CircleAlert,'amber'],
  'Disconnected':[Unplug,'red']
}
function useMonitor(){
  const [feed,set]=useState(null)
  const [online,connected]=useState(false)
  useEffect(()=>{
    let ws,dead=false,retry,timeout
    function open(){
      ws=new WebSocket('ws://'+location.host+'/ws')
      ws.onmessage=e=>{
        const msg=JSON.parse(e.data)
        connected(true)
        clearTimeout(timeout)
        timeout=setTimeout(()=>{connected(false);ws.close()},3500)
        set(prev=>{
          let points=prev?.generation===msg.generation?prev.points:[]
          if(msg.points.length && msg.points[0].i<=(points.at(-1)?.i||0))points=[]
          return {...msg,points:points.concat(msg.points).filter(p=>p.t>=msg.time-61)}
        })
      }
      ws.onclose=()=>{
        connected(false)
        clearTimeout(timeout)
        if(!dead)retry=setTimeout(open,1200)
      }
    }
    open()
    return ()=>{dead=true;clearTimeout(timeout);clearTimeout(retry);ws.close()}
  },[])
  return [feed,online]
}

const notes=[
  ['No motion','Someone sitting still can disappear from the motion signal.'],
  ['Motion intensity','This score compares movement with the baseline. It isn’t a probability.'],
  ['Signal gaps','Blank columns in the heatmap indicate missing measurements.'],
  ['Calibration','Recalibrate after moving the board, router or furniture.']
]
function Guide(){
  const [index,setIndex]=useState(0)
  return <div className="guide">
    <div className="row"><h3>Reading guide</h3>
      <div className="actions">
        <button className="icon small" aria-label="Previous tip" onClick={()=>setIndex((index+notes.length-1)%notes.length)}><ChevronLeft/></button>
        <span>{index+1} / {notes.length}</span>
        <button className="icon small" aria-label="Next tip" onClick={()=>setIndex((index+1)%notes.length)}><ChevronRight/></button>
      </div>
    </div>
    <p key={index} aria-live="polite"><strong>{notes[index][0]}. </strong>{notes[index][1]}</p>
  </div>
}

function Brand(){
  return <div className="brand">
    <svg aria-hidden="true" width="36" height="32" viewBox="0 0 36 32" fill="none" stroke="currentColor" strokeWidth="3.6">
      <path d="M2 13v6m6-11v16M14 1v30m6-26v22m6-17v12m6-8v4"/>
    </svg>CDPR
  </div>
}

function Metrics({feed:f}){
  const [Icon,color]=stateInfo[f.state]
  const ok=f.state!=='Disconnected'
  const intensity=f.intensity
  return <div className="metrics">
    <div><span>Activity</span><strong className={color}><Icon/>{f.state}</strong></div>
    <div><span>Signal strength</span><strong>{ok?f.rssi??'—':'—'} <small>dBm</small>
      <i className="bars">{[0,1,2,3,4].map(i=><b key={i} style={{height:6+4*i,opacity:ok&&f.rssi>=-90+i*10?1:.18}}/>)}</i>
    </strong></div>
    <div><span>Motion intensity</span><strong>{intensity??'—'}<small>%</small>
      <i className="meter">{Array.from({length:20},(_,i)=><b key={i} style={{opacity:i*5<intensity?1:.16}}/>)}</i>
    </strong></div>
    <div><span>Packet rate</span><strong>{ok?f.rate:0} <small>pkt/s</small></strong></div>
  </div>
}

function Events({events,all=false}){
  if(!events.length)return <p className="empty">Waiting for activity changes.</p>
  return <ol className={all?'events all':'events'}>{events.slice(0,all?100:7).map((event,i)=>{
    const [Icon,color]=stateInfo[event.state]
    return <li key={event.time+'-'+i}><span className={'event-icon '+color}><Icon/></span>
      <span>{event.state}</span><time title={new Date(event.time*1000).toLocaleString()}>{clock(event.time)}</time></li>
  })}</ol>
}

function Sessions({source,refresh}){
  const [result,set]=useState(null)
  useEffect(()=>{
    let alive=true
    fetch('/api/sessions').then(r=>r.json()).then(data=>{if(alive)set(data)}).catch(()=>{if(alive)set({error:true})})
    return ()=>{alive=false}
  },[source,refresh])
  if(result?.error)return <p>Could not load test sessions.</p>
  if(result?.source!==source)return <p>Loading sessions…</p>
  return <section className="sessions">
    <h2><History/>Saved tests · {source}</h2>
    {!result.rows.length?<div className="emptyLibrary"><History/><h3>No recordings yet</h3><p>Start a test for this source, then stop it to save your first recording here.</p></div>:
    result.rows.map(row=><div key={row.id} className="session row">
      <div><b>{row.label}</b><p>{new Date(row.start*1000).toLocaleString()} · {row.end?duration(row.end-row.start):'Recording'}{row.interrupted?' · Interrupted':''}</p></div>
      {row.end&&<a className="btn" href={'/api/export/'+row.id} download><Download/>Export CSV</a>}
    </div>)}
  </section>
}

function App(){
  const [feed,online]=useMonitor()
  const [freeze,setFreeze]=useState(null)
  const [page,navigate]=useState('Monitor')
  const [modal,show]=useState('')
  const [message,notify]=useState('')
  const [alerts,toggle]=useState(false)
  const [options,setOptions]=useState({ports:[],labels:Object.keys(tips)})
  const [label,setLabel]=useState('Walking')
  const [sensitivity,setSensitivity]=useState(50)
  const [source,setSource]=useState('')
  const [baud,setBaud]=useState(921600)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const last=useRef(null)
  const close=()=>{show('');setError('')}
  useEffect(()=>{
    if(!message)return
    const id=setTimeout(()=>notify(''),3200)
    return ()=>clearTimeout(id)
  },[message])
  useEffect(()=>{
    if(!feed)return
    if(last.current?.generation===feed.generation){
      if(alerts&&online&&feed.state==='Motion detected'&&last.current.state!==feed.state)
        notify((feed.simulated?'Simulation · ':'')+'Motion detected at '+clock(feed.time))
      if(last.current.progress!==null&&feed.progress===null&&feed.calibrated&&feed.state!=='Uncertain')
        notify('Baseline saved')
    }
    last.current=feed
  },[feed,alerts,online])
  function open(name){
    setError('')
    setSensitivity(feed.sensitivity)
    setSource(feed.source)
    setBaud(feed.baud)
    show(name)
    if(name==='Sensor source'||name==='Start test')
      fetch('/api/options').then(r=>r.json()).then(setOptions).catch(()=>setError('Cannot load sensor options.'))
  }
  async function command(action,extra={},success=''){
    setBusy(true)
    setError('')
    try{
      const r=await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action,generation:feed.generation,...extra})})
      if(!r.ok){const body=await r.json();throw Error(typeof body.detail==='string'?body.detail:'Could not apply the change.')}
      close()
      if(success)notify(success)
    }catch(e){if(modal)setError(e.message);else notify(e.message)}
    finally{setBusy(false)}
  }
  const root=useRef(null)
  const ready=!!feed
  useGSAP(()=>{
    if(!ready)return
    const mm=gsap.matchMedia()
    mm.add('(prefers-reduced-motion: no-preference)',()=>{
      gsap.from(root.current.querySelectorAll('.title h1, .title .actions, .field, .metrics, .dashboard, .sessions'),
        {autoAlpha:0,y:9,duration:.44,stagger:.048,ease:'power2.out',clearProps:'all'})
      const health=root.current.querySelector('.health')
      if(health)gsap.from(health.children,{opacity:.35,y:5,stagger:.05,duration:.3,
        scrollTrigger:{trigger:health,start:'top 99%',once:true}})
    })
    return ()=>mm.revert()
  },{scope:root,dependencies:[ready,page],revertOnUpdate:true})
  if(!feed)return <div className="loading"><Loader/>Connecting to the local monitor…</div>
  const f=online?feed:{...feed,state:'Disconnected',rate:0,intensity:null}
  const frozen=freeze?.generation===f.generation?freeze:null
  const recording=!!f.session
  const calibrating=f.progress!==null
  const offline=f.state==='Disconnected'
  const locked=busy||!online
  const monitor=page==='Monitor'
  return <>
    <header><div className="wrap row">
      <Brand/>
      <nav>{['Monitor','Test sessions'].map(name=>
        <button key={name} aria-current={page===name?'page':undefined} onClick={()=>{if(page!==name)setFreeze(null);navigate(name)}}>{name}</button>)}</nav>
      <div className="actions utilities">
        <button className="source" onClick={()=>open('Sensor source')}>
          {f.simulated?<FlaskConical/>:<Cable/>}{f.simulated?'Simulated data':f.source}<ChevronDown/>
        </button>
        <button className="icon" title="In-app motion alerts" aria-label="In-app motion alerts" aria-pressed={alerts}
          onClick={()=>{toggle(!alerts);notify(alerts?'Motion alerts off':'Motion alerts on in this tab')}}>{alerts?<Bell/>:<BellOff/>}</button>
        <button className="icon" title="Settings" aria-label="Settings" onClick={()=>open('Settings')}><Settings2/></button>
      </div>
    </div></header>
    <main className="wrap" ref={root}>
      <div className={'title '+(monitor?'':'library')}>
        <div className="heading">
          <div className="statusLine">
            <span className={'connection '+(offline?'red':'')}><i/>{!online?'Reconnecting':offline?'Disconnected':'Streaming'}</span>
            <span>{f.simulated?'Simulator':f.source}</span>
            <time>{clock(f.time)}</time>
          </div>
          <h1 className="max-w-5xl">{monitor?'Room monitor':'Test sessions'}</h1>
        </div>
        <div className="actions">
          {monitor?<button className="btn" disabled={locked||recording||calibrating||offline} onClick={()=>open('Calibrate')}><ScanLine/>Calibrate</button>:
          <button className="btn" disabled={locked||recording||calibrating} onClick={()=>open('Delete local data')}><Trash2/>Delete data</button>}
          {recording?<button className="btn stop" disabled={locked} onClick={()=>command('stop',{},'Test saved to Test sessions')}><Square/>Stop test</button>:
          <button className="btn primary" disabled={locked||calibrating||offline||!f.calibrated} onClick={()=>open('Start test')}><Play/>Start test</button>}
        </div>
        {monitor&&<Field key={f.generation} points={(frozen||f).points} offline={offline} time={(frozen||f).time}/>}
      </div>
      {!online&&<div className="notice">Local service unavailable. Retrying automatically. Last readings are frozen.</div>}
      {online&&offline&&<div className="notice">Waiting for valid CSI packets on {f.source}. Check the cable, firmware and baud rate.</div>}
      {online&&!offline&&!calibrating&&!f.calibrated&&<div className="notice">Calibrate the empty room to enable motion detection.</div>}
      {calibrating&&<div className="notice"><ScanLine/>Learning baseline · {Math.floor(f.progress*100)}%
        <progress max="1" value={f.progress}/><button onClick={()=>command('cancel')} disabled={locked}>Cancel</button></div>}
      {recording&&<div className="notice"><Timer/>{f.label} · Recording {duration(f.time-f.start)}</div>}
      {monitor?<><Metrics feed={f}/>
        <div className="dashboard grid-flow-dense">
          <Signals key={f.generation} feed={f} freeze={frozen} setFreeze={setFreeze}/>
          <aside>
            <div className="row activityHead"><h2>Activity log</h2><button className="link" onClick={()=>open('Activity log')}>View all <ArrowRight/></button></div>
            <Events events={f.events}/>
            <Guide/>
          </aside>
        </div>
        <footer className="health">
          <span><Wifi/>Channel {f.channel??'—'}</span>
          <span>Noise floor {offline?'—':f.noise} dBm</span>
          <span>Max gap {f.gap.toFixed(2)} s</span>
          <span>{f.rejected} rejected</span>
          <span><ShieldCheck/>Local processing</span>
        </footer></>:<Sessions source={f.source} refresh={f.session||f.generation}/>}
    </main>
    {modal&&<Dialog title={modal} close={close}>
      {modal==='Activity log'&&<><p>{f.source} · Last 100 changes, newest first</p><Events events={f.events} all/></>}
      {modal==='Start test'&&<>
        <p>{f.simulated?'This records synthetic data only.':'Record only with everyone’s consent.'} Save measurements locally until you stop the test.</p>
        <label>Test label<select value={label} onChange={e=>setLabel(e.target.value)}>{options.labels.map(t=><option key={t}>{t}</option>)}</select></label>
        <p>{f.simulated?'The simulation continues its preset movement cycle. Labels do not change its signal.':tips[label]}</p>
        <button className="btn primary" disabled={locked} onClick={()=>command('record',{label})}><Play/>Start recording</button>
      </>}
      {modal==='Calibrate'&&<>
        <p>{f.simulated?'Run an 8-second quiet simulation. This baseline is only for simulated data.':'Leave the room empty for 5 minutes. Keep the ESP32 and router fixed. Short gaps pause calibration. A disconnect restarts it.'}</p>
        <p>Completing calibration replaces the baseline for this source and channel.</p>
        <button className="btn primary" disabled={locked} onClick={()=>command('calibrate')}><ScanLine/>Begin calibration</button>
      </>}
      {modal==='Sensor source'&&<>
        <p>For live sensing, run Set up CDPR Wi-Fi.cmd first. Keep the laptop and ESP32 on the same local network. The dashboard sends small test packets to the connected board while this source is active.</p>
        <label>Input<select value={source} onChange={e=>setSource(e.target.value)}>
          <option value="Simulator">Simulator</option>
          {[...new Set([...options.ports,...(f.simulated?[]:[f.source])])].map(port=><option key={port}>{port}</option>)}
        </select></label>
        {source!=='Simulator'&&<label>Baud rate<select value={baud} onChange={e=>setBaud(Number(e.target.value))}>
          {[115200,460800,921600].map(v=><option key={v}>{v}</option>)}</select></label>}
        {!options.ports.length&&<p>No serial ports detected. Connect the board with a data cable.</p>}
        <div className="actions"><button className="btn" onClick={()=>open('Sensor source')}>Refresh ports</button>
        <button className="btn primary" disabled={locked||recording||calibrating} onClick={()=>command('source',{source,baud})}>Apply source</button></div>
      </>}
      {modal==='Settings'&&<>
        <p>{f.source} · {f.count.toLocaleString()} valid packets · Sequence {f.sequence??'—'}</p>
        <label>Motion sensitivity · {sensitivity}%<input type="range" value={sensitivity} onChange={e=>setSensitivity(Number(e.target.value))}/></label>
        <p>Higher sensitivity detects smaller changes and can increase false alerts. This setting applies until the source or service restarts.</p>
        <div className="actions"><button className="btn" disabled={recording||calibrating} onClick={()=>open('Delete local data')}><Trash2/>Delete data</button>
        <button className="btn primary" disabled={locked||recording||calibrating} onClick={()=>command('sensitivity',{value:sensitivity},'Sensitivity updated')}><Check/>Save</button></div>
      </>}
      {modal==='Delete local data'&&<>
        <p>This permanently removes tests, recent activity and saved baselines for {f.source}. Previously downloaded CSV files stay on disk. Streaming will continue.</p>
        <div className="actions"><button className="btn" onClick={close}>Cancel</button>
        <button className="btn stop" disabled={locked||recording||calibrating} onClick={()=>command('delete',{},'Local data deleted')}><Trash2/>Delete permanently</button></div>
      </>}
      {error&&<p role="alert" className="red">{error}</p>}
    </Dialog>}
    {message&&<div className="toast" role="status">{message}<button className="icon" aria-label="Dismiss" onClick={()=>notify('')}><X/></button></div>}
  </>
}

createRoot(document.getElementById('root')).render(<App/>)
