import { renderHook } from '@testing-library/react';
import { useWatch } from 'react-hook-form';
import { beforeEach, describe, expect, it, type Mock, vi } from 'vitest';
import { useFormProviderContext } from '../provider/form-provider';
import { type FormField } from '../types';
import useDataSourceDependentValue from './useDataSourceDependentValue';

vi.mock('react-hook-form', () => ({
  useWatch: vi.fn(),
}));

vi.mock('../provider/form-provider', () => ({
  useFormProviderContext: vi.fn(),
}));

const mockUseWatch = useWatch as Mock;
const mockUseFormProviderContext = useFormProviderContext as Mock;
const control = {};

const makeField = (questionOptions: FormField['questionOptions']): FormField => ({
  id: 'dependent-question',
  type: 'obs',
  questionOptions,
});

describe('useDataSourceDependentValue', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseFormProviderContext.mockReturnValue({ methods: { control } });
  });

  it('returns undefined instead of exposing all form values when no referenced field is configured', () => {
    mockUseWatch.mockReturnValue({ unrelatedQuestion: 'changing-value' });

    const field = makeField({ rendering: 'ui-select-extended' });
    const { result } = renderHook(() => useDataSourceDependentValue(field));

    expect(mockUseWatch).toHaveBeenCalledWith({ control, name: undefined, exact: true, disabled: true });
    expect(result.current).toBeUndefined();
  });

  it('watches and returns only the datasource referenced field', () => {
    mockUseWatch.mockReturnValue('parent-answer');

    const field = makeField({
      rendering: 'ui-select-extended',
      datasource: {
        name: 'dependent-datasource',
        config: { referencedField: 'parent-question' },
      },
    });
    const { result } = renderHook(() => useDataSourceDependentValue(field));

    expect(mockUseWatch).toHaveBeenCalledWith({
      control,
      name: 'parent-question',
      exact: true,
      disabled: false,
    });
    expect(result.current).toBe('parent-answer');
  });

  it('continues to support the legacy top-level datasource config', () => {
    mockUseWatch.mockReturnValue('legacy-parent-answer');

    const field = makeField({
      rendering: 'ui-select-extended',
      config: { referencedField: 'legacy-parent-question' },
    });
    const { result } = renderHook(() => useDataSourceDependentValue(field));

    expect(mockUseWatch).toHaveBeenCalledWith({
      control,
      name: 'legacy-parent-question',
      exact: true,
      disabled: false,
    });
    expect(result.current).toBe('legacy-parent-answer');
  });
});
