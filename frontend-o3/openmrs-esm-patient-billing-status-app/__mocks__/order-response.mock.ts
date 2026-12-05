export const mockOrdersResponse = {
  data: {
    patientUuid: 'patient-1',
    readOnly: true,
    invoices: [],
    claims: [],
    orders: [
      {
        name: 'ORD-001',
        date_order: '2024-01-01',
        order_lines: [
          {
            id: 1,
            name: 'Not Invoiced',
            qty_invoiced: 0,
            qty_to_invoice: 1,
            invoice_lines: [],
          },
          {
            id: 2,
            name: 'Partially Invoiced',
            qty_invoiced: 1,
            qty_to_invoice: 1,
            invoice_lines: [],
          },
          {
            id: 3,
            name: 'Fully Invoiced',
            qty_invoiced: 1,
            qty_to_invoice: 0,
            invoice_lines: [],
          },
        ],
      },
    ],
  },
};
