import React,{useEffect,useRef} from 'react'
import {X} from 'lucide-react'

export default function Dialog({title,children,close}){
  const ref=useRef()
  useEffect(()=>{
    const el=ref.current
    el.showModal()
    return ()=>el.close()
  },[])
  return <dialog ref={ref} onCancel={close} aria-labelledby="dialog-title"
    onClick={e=>{if(e.target===ref.current)close()}}>
    <div className="content">
      <div className="row"><h2 id="dialog-title">{title}</h2>
        <button aria-label="Close" className="icon" onClick={close}><X/></button>
      </div>
      {children}
    </div>
  </dialog>
}
