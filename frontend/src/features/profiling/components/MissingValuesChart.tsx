import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import {
  formatNumber,
  formatPercentage,
} from '@/lib/format'

import type { MissingChartDatum } from '../lib/chartData'

interface MissingValuesChartProps {
  data: MissingChartDatum[]
  height: number
}

const TOOLTIP_STYLE = {
  backgroundColor: '#faf9f6',
  border: '1px solid #d7d1c8',
  borderRadius: 8,
  color: '#171717',
  fontSize: 12,
} as const

export function MissingValuesChart({
  data,
  height,
}: MissingValuesChartProps) {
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
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="#d7d1c8"
            horizontal={false}
          />
          <XAxis
            type="number"
            dataKey="missingCount"
            allowDecimals={false}
            tick={{ fill: '#6b655e', fontSize: 12 }}
            stroke="#beb6aa"
          />
          <YAxis
            type="category"
            dataKey="label"
            width={132}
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
              const datum = item?.payload as MissingChartDatum | undefined
              const percentage =
                datum?.missingPercentage !== null &&
                datum?.missingPercentage !== undefined
                  ? ` (${formatPercentage(datum.missingPercentage)} of rows)`
                  : ''
              return [`${formatNumber(count)} missing${percentage}`, 'Missing cells']
            }}
          />
          <Bar
            dataKey="missingCount"
            name="Missing cells"
            fill="#965e3c"
            radius={[0, 4, 4, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
