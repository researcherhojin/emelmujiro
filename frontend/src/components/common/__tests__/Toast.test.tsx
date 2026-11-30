import React from 'react';
import { render, screen } from '@testing-library/react';
import Toast from '../Toast';

describe('Toast', () => {
  it('renders a success alert with green background', () => {
    render(<Toast message="Saved successfully" type="success" />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Saved successfully');
    expect(alert.className).toContain('bg-green-600');
  });

  it('renders an error alert with red background', () => {
    render(<Toast message="Save failed" type="error" />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Save failed');
    expect(alert.className).toContain('bg-red-600');
  });
});
