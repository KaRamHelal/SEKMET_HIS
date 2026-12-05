import React, { useState } from 'react';
import { vi, describe, it, expect, afterEach, beforeEach, type Mock } from 'vitest';
import userEvent from '@testing-library/user-event';
import { act, render, screen } from '@testing-library/react';
import { type FormField } from '../../../types';
import { useFormProviderContext } from '../../../provider/form-provider';
import Dropdown from './dropdown.component';

vi.mock('../../../provider/form-provider', () => ({
  useFormProviderContext: vi.fn(),
}));

const mockUseFormProviderContext = useFormProviderContext as Mock;

const question: FormField = {
  label: 'Patient past program.',
  type: 'obs',
  questionOptions: {
    rendering: 'select',
    concept: '1c43b05b-b6d8-4eb5-8f37-0b14f5347568',
    answers: [
      {
        label: 'HIV Care and Treatment',
        value: '6ddd933a-e65c-4f35-8884-c555b50c55e1',
      },
      {
        label: 'Oncology Screening and Diagnosis Program',
        value: '12f7be3d-fb5d-47dc-b5e3-56c501be80a6',
      },
      {
        label: 'Fight Malaria Initiative',
        value: '14cd2628-8a33-4b93-9c10-43989950bba0',
      },
    ],
  },
  meta: {},
  id: 'patient-past-program',
};

const renderDropdown = async (initialValue = null) => {
  const setFieldValue = vi.fn();
  const ControlledDropdown = () => {
    const [value, setValue] = useState(initialValue);
    return (
      <Dropdown
        field={question}
        value={value}
        errors={[]}
        warnings={[]}
        setFieldValue={(nextValue) => {
          setValue(nextValue);
          setFieldValue(nextValue);
        }}
      />
    );
  };
  await act(() => render(<ControlledDropdown />));
  return setFieldValue;
};

describe('dropdown input field', () => {
  beforeEach(() => {
    mockUseFormProviderContext.mockReturnValue({
      layoutType: 'small-desktop',
      sessionMode: 'enter',
      workspaceLayout: 'minimized',
      formFieldAdapters: {},
    });
  });

  afterEach(() => {
    question.meta = {};
  });

  it('should emit a newly selected answer', async () => {
    const user = userEvent.setup();
    const setFieldValue = await renderDropdown();
    const dropdownWidget = screen.getByRole('combobox', { name: /Patient past program./ });
    await user.click(dropdownWidget);
    const fightMalariaOption = screen.getByText('Fight Malaria Initiative');
    await user.click(fightMalariaOption);

    expect(setFieldValue).toHaveBeenLastCalledWith('14cd2628-8a33-4b93-9c10-43989950bba0');
    expect(dropdownWidget).toHaveTextContent('Fight Malaria Initiative');
  });

  it('should replace an existing answer', async () => {
    const user = userEvent.setup();
    const setFieldValue = await renderDropdown('6ddd933a-e65c-4f35-8884-c555b50c55e1');
    const dropdownWidget = screen.getByRole('combobox', { name: /Patient past program./ });
    expect(dropdownWidget).toHaveTextContent('HIV Care and Treatment');

    await user.click(dropdownWidget);
    const oncologyScreeningOption = screen.getByText('Oncology Screening and Diagnosis Program');
    await user.click(oncologyScreeningOption);

    expect(setFieldValue).toHaveBeenLastCalledWith('12f7be3d-fb5d-47dc-b5e3-56c501be80a6');
    expect(dropdownWidget).toHaveTextContent('Oncology Screening and Diagnosis Program');
  });

  it('should clear selection when empty option is selected', async () => {
    const user = userEvent.setup();
    const setFieldValue = await renderDropdown('6ddd933a-e65c-4f35-8884-c555b50c55e1');
    const dropdownWidget = screen.getByRole('combobox', { name: /Patient past program./ });

    await user.click(dropdownWidget);
    await user.click(screen.getByText('Choose an option'));

    expect(setFieldValue).toHaveBeenLastCalledWith(null);
    expect(dropdownWidget).toHaveTextContent('Choose an option');
  });
});
