import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import '@testing-library/jest-dom/vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { usePatientIdentifierTypes } from './patient-identifier-type.resource';
import { PatientIdentifierTypeSearchBox } from './patient-identifier-type-search';

const mockUsePatientIdentifierTypes = vi.mocked(usePatientIdentifierTypes);

vi.mock('./patient-identifier-type.resource', () => ({
  usePatientIdentifierTypes: vi.fn(),
}));

describe('PatientIdentifierTypeSearchBox', () => {
  it('searches and renders the OpenMRS patient identifier type using the SEKMET label', async () => {
    mockUsePatientIdentifierTypes.mockReturnValue({
      data: [
        { uuid: '05a29f94-c0ed-11e2-94be-8c13b969e334', display: 'OpenMRS ID' },
        { uuid: 'national-id', display: 'National ID' },
      ],
      isLoading: false,
    });
    const user = userEvent.setup();
    render(<PatientIdentifierTypeSearchBox value="" setPatientIdentifierTypeUuid={vi.fn()} />);

    await user.type(screen.getByRole('textbox'), 'sekmet');

    expect(screen.getByText('SEKMET Patient ID')).toBeInTheDocument();
    expect(screen.queryByText('OpenMRS ID')).not.toBeInTheDocument();
  });
});
