import { describe, expect, it } from 'vitest'

import {
  buildCategoricalChartData,
  buildMissingChartData,
  getCategoricalChartColumns,
  getMissingColumnsForTable,
  getTypeBreakdown,
  truncateChartLabel,
} from '@/features/profiling/lib/chartData'
import type {
  ColumnStatistic,
  ProfileSummary,
} from '@/features/profiling/types/profiling'
import {
  createTestProfileReport,
  TEST_PROFILE_COLUMN_STATISTICS,
} from '@/test/fixtures'

function createColumn(
  overrides: Partial<ColumnStatistic> & { column: string },
): ColumnStatistic {
  return {
    position: 0,
    data_type: 'categorical',
    non_null_count: 100,
    missing_count: 0,
    missing_percentage: 0,
    unique_count: 2,
    ...overrides,
  } as ColumnStatistic
}

describe('truncateChartLabel', () => {
  it('leaves short values intact and truncates long values to the requested length', () => {
    expect(truncateChartLabel('country')).toBe('country')
    expect(truncateChartLabel('a'.repeat(28))).toHaveLength(28)
    expect(truncateChartLabel('a'.repeat(29))).toBe(`${'a'.repeat(27)}…`)
    expect(truncateChartLabel('abcdefghij', 5)).toBe('abcd…')
  })
})

describe('buildMissingChartData', () => {
  it('charts only columns with missing values, ranked by count then column name', () => {
    const columns: ColumnStatistic[] = [
      createColumn({ column: 'beta', missing_count: 4, missing_percentage: 4 }),
      createColumn({ column: 'alpha', missing_count: 4, missing_percentage: 4 }),
      createColumn({ column: 'zero', missing_count: 0, missing_percentage: 0 }),
      createColumn({
        column: 'gamma',
        missing_count: 9,
        missing_percentage: 9.5,
      }),
    ]

    expect(buildMissingChartData(columns)).toEqual({
      data: [
        {
          column: 'gamma',
          label: 'gamma',
          missingCount: 9,
          missingPercentage: 9.5,
        },
        {
          column: 'alpha',
          label: 'alpha',
          missingCount: 4,
          missingPercentage: 4,
        },
        {
          column: 'beta',
          label: 'beta',
          missingCount: 4,
          missingPercentage: 4,
        },
      ],
      totalColumnsWithMissing: 3,
      truncated: false,
    })
  })

  it('caps the chart at ten columns by default and reports truncation', () => {
    const columns = Array.from({ length: 12 }, (_, index) =>
      createColumn({
        column: `column_${String(index + 1).padStart(2, '0')}`,
        missing_count: index + 1,
      }),
    )

    const result = buildMissingChartData(columns)

    expect(result.data).toHaveLength(10)
    expect(result.totalColumnsWithMissing).toBe(12)
    expect(result.truncated).toBe(true)
    expect(result.data[0]?.column).toBe('column_12')
    expect(result.data.at(-1)?.column).toBe('column_03')
  })

  it('truncates long column labels while keeping the raw column key', () => {
    const longName = 'extremely_long_column_name_for_missing_values'
    const result = buildMissingChartData(
      [
        createColumn({
          column: longName,
          missing_count: 3,
          missing_percentage: null,
        }),
      ],
      1,
    )

    expect(result.data).toEqual([
      {
        column: longName,
        label: `${longName.slice(0, 27)}…`,
        missingCount: 3,
        missingPercentage: null,
      },
    ])
  })
})

describe('getMissingColumnsForTable', () => {
  it('prefers persisted quality-report columns sorted by missing count', () => {
    const qualityColumns = [
      { column: 'email', missing_count: 2, missing_percentage: 2 },
      { column: 'age', missing_count: 8, missing_percentage: 8 },
    ]

    expect(
      getMissingColumnsForTable(qualityColumns, TEST_PROFILE_COLUMN_STATISTICS),
    ).toEqual([
      { column: 'age', missing_count: 8, missing_percentage: 8 },
      { column: 'email', missing_count: 2, missing_percentage: 2 },
    ])
  })

  it('falls back to column statistics when quality columns are absent or empty', () => {
    const fallback = [
      { column: 'email', missing_count: 12, missing_percentage: 10 },
      { column: 'age', missing_count: 6, missing_percentage: 5 },
    ]

    expect(
      getMissingColumnsForTable(undefined, TEST_PROFILE_COLUMN_STATISTICS),
    ).toEqual(fallback)
    expect(
      getMissingColumnsForTable([], TEST_PROFILE_COLUMN_STATISTICS),
    ).toEqual(fallback)
  })
})

describe('buildCategoricalChartData', () => {
  it('maps persisted top values with labels and preserves truncation flags', () => {
    const column = createColumn({
      column: 'country',
      values_redacted: false,
      top_values: [
        { value: 'US', count: 60, percentage: 50, truncated: false },
        {
          value: 'A very long category label that exceeds the chart label limit',
          count: 4,
          percentage: 3.33,
          truncated: true,
        },
        { value: '', count: 2, percentage: 1.67 },
      ],
    })

    expect(buildCategoricalChartData(column)).toEqual([
      {
        label: 'US',
        fullValue: 'US',
        count: 60,
        percentage: 50,
        truncated: false,
      },
      {
        label: 'A very long category label …',
        fullValue:
          'A very long category label that exceeds the chart label limit',
        count: 4,
        percentage: 3.33,
        truncated: true,
      },
      {
        label: '(empty string)',
        fullValue: '',
        count: 2,
        percentage: 1.67,
        truncated: false,
      },
    ])
  })

  it('returns no chart data for missing, redacted or top-value-free columns', () => {
    expect(buildCategoricalChartData(undefined)).toEqual([])
    expect(
      buildCategoricalChartData(
        createColumn({
          column: 'email',
          values_redacted: true,
          top_values: [
            { value: '[redacted]', count: 108, percentage: 90 },
          ],
        }),
      ),
    ).toEqual([])
    expect(
      buildCategoricalChartData(createColumn({ column: 'notes' })),
    ).toEqual([])
  })
})

describe('getCategoricalChartColumns', () => {
  it('excludes redacted columns and columns without persisted top values', () => {
    const columns = createTestProfileReport().column_statistics

    expect(
      getCategoricalChartColumns(columns).map((column) => column.column),
    ).toEqual(['country'])
    expect(
      getCategoricalChartColumns([
        ...columns,
        createColumn({ column: 'notes', top_values: [] }),
        createColumn({
          column: 'plan',
          top_values: [{ value: 'Free', count: 90, percentage: 75 }],
        }),
      ]).map((column) => column.column),
    ).toEqual(['country', 'plan'])
  })
})

describe('getTypeBreakdown', () => {
  it('returns only non-zero categories in presentation order', () => {
    const summary = createTestProfileReport().summary as ProfileSummary

    expect(getTypeBreakdown(summary)).toEqual([
      { label: 'Numeric', count: 2 },
      { label: 'Categorical', count: 1 },
      { label: 'String', count: 1 },
      { label: 'Boolean', count: 1 },
      { label: 'Datetime', count: 1 },
    ])
    expect(getTypeBreakdown(undefined)).toEqual([])
  })
})
