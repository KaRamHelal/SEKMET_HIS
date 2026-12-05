import { Type } from '../../openmrs-esm-core/packages/framework/esm-config/src/types';
import { configSchema } from './config-schema';

jest.mock('@openmrs/esm-framework', () => ({
  ...jest.requireActual('../../openmrs-esm-core/packages/framework/esm-config/src/types'),
  validators: jest.requireActual('../../openmrs-esm-core/packages/framework/esm-config/src/validators/validators')
    .validators,
}));

describe('medical supply configuration', () => {
  it('accepts only the supported quantity-unit lookup modes as strings', () => {
    const mapSchema = configSchema.quantityUnits.map;
    const validate = mapSchema._validators[0];

    expect(mapSchema._type).toBe(Type.String);
    expect(validate('answers')).toBeUndefined();
    expect(validate('setMembers')).toBeUndefined();
    expect(validate('invalid')).toEqual(expect.any(String));
  });
});
