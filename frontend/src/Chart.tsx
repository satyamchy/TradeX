import { useEffect, useRef } from 'react'
import { createChart, CandlestickSeries, HistogramSeries, LineSeries, ColorType, type UTCTimestamp } from 'lightweight-charts'
import type { Row } from './services/api'
export function Chart({ bars, lines = ['fast', 'slow'], volume = false }: { bars: Row[], lines?: string[], volume?: boolean }) {
    const node = useRef<HTMLDivElement>(null)
    useEffect(() => {
        const chart = createChart(node.current!, { autoSize: true,
            handleScroll: { horzTouchDrag: true, vertTouchDrag: false },
            layout: { background: { type: ColorType.Solid, color: '#111b29' }, textColor: '#abbacf' }, grid: { vertLines: { color: '#1b293c' }, horzLines: { color: '#1b293c' } }, timeScale: { timeVisible: true } })
        // Display exchange wall time on the UTC chart axis.
        const time = (b: Row) => (b.time + 19800) as UTCTimestamp
        chart.addSeries(CandlestickSeries).setData(bars.map(b => ({ time: time(b), open: b.open, high: b.high, low: b.low, close: b.close })))
        if (volume) {
            chart.priceScale('right').applyOptions({scaleMargins:{top:0.07,bottom:0.26}})
            const histogram = chart.addSeries(HistogramSeries,{priceScaleId:'volume',priceFormat:{type:'volume'},lastValueVisible:false})
            histogram.priceScale().applyOptions({scaleMargins:{top:0.8,bottom:0}})
            histogram.setData(bars.map(b=>({time:time(b),value:b.volume,color:b.close>=b.open?'#348e79':'#ac545e'})))
        }
        lines.forEach((key, i) => chart.addSeries(LineSeries, { color: ['#62bcff', '#ffb453', '#e599ff'][i], lineWidth: 2 }).setData(bars.filter(b => b[key] != null).map(b => ({ time: time(b), value: b[key] }))))
        chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, bars.length - (node.current!.clientWidth < 500 ? 40 : 100)), to: bars.length + 2 })
        return () => chart.remove()
    }, [bars, lines.join(), volume])
    return <><div ref={node} style={{ height: 340 }} /><small>IST · Charts by <a href="https://www.tradingview.com/">TradingView</a></small></>
}

