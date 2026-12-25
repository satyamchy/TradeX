import {useEffect,createContext,useContext,useRef,useState,type ReactNode} from 'react'
import {guides} from './helpContent'
import './help.css'

type Groups = Record<string,Record<string,[string,ReactNode]>>
const OpenGuide=createContext<((path?:string)=>void)|null>(null)

export function HelpButton({path,label,nav,mini}:{path?:string,label?:string,nav?:boolean,mini?:boolean}){
 const open=useContext(OpenGuide)
 const name=nav?'Help':'Help for '+(label||'this page')
 return open?<button type="button" className={nav?'guideNav':'guideIcon'} aria-label={name}
   aria-haspopup="dialog" title={name} onClick={()=>open(path)}>{nav&&!mini?'?  Help':'?'}</button>:null
}

export function HelpProvider({current,groups,children}:{current:string,groups:Groups,children:ReactNode}){
 const [visible,show]=useState(false)
 const [selected,set]=useState(current)
 const dialog=useRef<HTMLDialogElement>(null)
 useEffect(()=>{if(dialog.current?.open)dialog.current.close()},[current])
 const entries=Object.entries(groups)
 const group=entries.find(([,pages])=>Object.hasOwn(pages,selected))
 const page=group?.[1][selected][0]
 const guide=guides[selected]
 function open(path=current){
   show(true)
   set(path)
   const panel=dialog.current!
   if(!panel.open)panel.showModal()
   panel.scrollTop=0
 }
 return <OpenGuide.Provider value={open}>{children}
 <dialog className="guideDrawer" ref={dialog} onClose={()=>show(false)} aria-labelledby="guideTitle"
   onClick={e=>{if(e.target===e.currentTarget&&e.clientX<e.currentTarget.getBoundingClientRect().left)e.currentTarget.close()}}>
   <div className="guideTop"><strong id="guideTitle">Help &amp; Workflow Guide</strong>
     <button type="button" aria-label="Close help" onClick={()=>dialog.current?.close()}>✕</button></div>
   {visible&&<div className="guideBody">
    <select aria-label="Help topic" value={selected} onChange={e=>open(e.target.value)}>
     {entries.map(([section,pages])=><optgroup label={section} key={section}>
       {Object.entries(pages).map(([key,[title]])=><option value={key} key={key}>{title}</option>)}
     </optgroup>)}
    </select>
    {selected!==current&&<button className="guideBack" onClick={()=>open()}>← Current page</button>}
    {guide&&<article key={selected}>
      <small>{group?.[0]}</small><h2>{page}</h2><p>{guide.purpose}</p>
      <div className="guideSafety">Paper by default · Wallet trades are simulated · Live orders require authorization in Command Center</div>
      <ol className="guideFlow" aria-label="Suggested workflow">{[guide.before,page,guide.next].map((s,i)=><li key={i}>{s}</li>)}</ol>
      <details open><summary>Steps, inputs &amp; controls</summary><ol>{guide.steps.map(s=><li key={s}>{s}</li>)}</ol></details>
      <details open><summary>How it works &amp; what to expect</summary><p>{guide.mechanics}</p></details>
      <details><summary>Practical example</summary><p>{guide.example}</p></details>
      <details><summary>Troubleshooting</summary><p>{guide.fix}</p></details>
      <p className="guideNext">Suggested next step → {guide.next}</p>
    </article>}
   </div>}
 </dialog></OpenGuide.Provider>
}
