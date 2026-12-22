import { createContext, useContext } from 'react'

export const unavailableControls = {trading:false, buying:false, selling:false, ai_analysis:false}
type Controls = typeof unavailableControls

export function validControls(value: unknown): value is Controls {
  return !!value && typeof value === 'object' &&
    Object.keys(unavailableControls).every(key => typeof (value as Record<string,unknown>)[key] === 'boolean')
}

export const DeskControls = createContext<Controls>({trading:true, buying:true, selling:true, ai_analysis:true})
export function useControls() {
  const flags = useContext(DeskControls)
  return {...flags, canBuy: flags.trading && flags.buying, canSell: flags.trading && flags.selling}
}
