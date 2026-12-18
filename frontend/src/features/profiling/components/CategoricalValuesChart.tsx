import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { formatNumber, formatPercentage } from '@/lib/format'

import type { CategoricalChartDatum } from '../lib/chartData'

interface CategoricalValuesChartProps {
  data: CategoricalChartDatum[]
  height: number
  ariaLabel: string
}

const TOOLTIP_STYLE = {
  backgroundColor: '#faf9f6',
  border: '1px solid #d7d1c8',
  borderRadius: 8,
  color: '#171717',
  fontSize: 12,
} as const

export function CategoricalValuesChart({
  data,
  height,
  ariaLabel,
}: CategoricalValuesChartProps) {
  return (
    <div style={{ height }} className="w-full min-w-0">
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 560, height }}
      >
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 8, right: 28, bottom: 8, left: 4 }}
          accessibilityLayer
          aria-label={ariaLabel}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="#d7d1c8"
            horizontal={false}
          />
          <XAxis
            type="number"
            dataKey="count"
            allowDecimals={false}
            tick={{ fill: '#6b655e', fontSize: 12 }}
            stroke="#beb6aa"
          />
          <YAxis
            type="category"
            dataKey="label"
            width={148}
            interval={0}
            tick={{ fill: '#292725', fontSize: 12 }}
            stroke="#beb6aa"
          />
          <Tooltip
            cursor={{ fill: 'rgba(166, 106, 69, 0.08)' }}
            contentStyle={TOOLTIP_STYLE}
            labelStyle={{ color: '#171717', fontWeight: 600 }}
            formatter={(value, _name, item) => {
              const count =
                typeof value === 'number' ? value : Number(value ?? 0)
              const datum = item?.payload as CategoricalChartDatum | undefined
              const percentage =
                datum?.percentage !== null && datum?.percentage !== undefined
                  ? ` (${formatPercentage(datum.percentage)} of records)`
                  : ''
              return [`${formatNumber(count)} records${percentage}`, 'Count']
            }}
          />
          <Bar
            dataKey="count"
            name="Count"
            fill="#a66a45"
            radius={[0, 4, 4, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
