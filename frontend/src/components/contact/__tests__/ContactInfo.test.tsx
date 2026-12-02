import React from 'react';
import { vi, describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import ContactInfo from '../ContactInfo';
import { CONTACT_EMAIL, CONTACT_PHONE_INTL } from '../../../utils/constants';

vi.mock('lucide-react', () => ({
  Mail: (props: Record<string, unknown>) => <div data-testid="mail-icon" {...props} />,
  Phone: (props: Record<string, unknown>) => <div data-testid="phone-icon" {...props} />,
}));

describe('ContactInfo', () => {
  it('renders without crashing', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);
    expect(document.body).toBeInTheDocument();
  });

  it('displays the email address with a mailto link', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);

    const emailLink = screen.getByRole('link', {
      name: (name) => name.toLowerCase().includes(CONTACT_EMAIL.toLowerCase()),
    });
    expect(emailLink).toBeInTheDocument();
    expect(emailLink).toHaveAttribute('href', `mailto:${CONTACT_EMAIL}`);
  });

  it('displays the email icon', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);
    expect(screen.getByTestId('mail-icon')).toBeInTheDocument();
  });

  it('displays the phone icon', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);
    expect(screen.getByTestId('phone-icon')).toBeInTheDocument();
  });

  it('displays the phone section with translated title', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);

    expect(screen.getByText('contact.info.phoneLabel')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /contact.info.phoneLabel/ })).toHaveAttribute(
      'href',
      `tel:${CONTACT_PHONE_INTL.replace(/[^+\d]/g, '')}`
    );
  });

  it('displays business hours section', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);

    expect(screen.getByText('contact.info.businessHours')).toBeInTheDocument();
    expect(screen.getByText('contact.info.weekdays')).toBeInTheDocument();
    expect(screen.getByText('contact.info.weekends')).toBeInTheDocument();
  });

  it('displays quick response section', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);

    expect(screen.getByText('contact.info.quickResponse')).toBeInTheDocument();
    expect(screen.getByText('contact.info.responseMessage')).toBeInTheDocument();
  });

  it('renders the email link with correct aria-label', () => {
    render(<ContactInfo emailHref={`mailto:${CONTACT_EMAIL}`} />);

    const emailLink = screen.getByRole('link', { name: /contact.info.emailLabel/ });
    expect(emailLink).toHaveAttribute('aria-label', `contact.info.emailLabel: ${CONTACT_EMAIL}`);
  });
});
