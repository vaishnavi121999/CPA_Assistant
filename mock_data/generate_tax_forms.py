"""
Generate mock tax form PDF files for testing.
Creates simple PDF files with realistic data for W-2, 1099-INT, 1099-NEC, etc.
"""
from fpdf import FPDF
import os

# Create output directory
output_dir = os.path.join(os.path.dirname(__file__), "tax_forms")
os.makedirs(output_dir, exist_ok=True)


def create_w2_pdf():
    """Create a mock W-2 form PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    
    pdf.cell(200, 10, txt="Form W-2 Wage and Tax Statement", ln=True, align="C")
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Employer EIN (Box b): 12-3456789", ln=True)
    pdf.cell(100, 10, txt="Employer name (Box c): Acme Corporation", ln=True)
    pdf.cell(100, 10, txt="Employee SSN (Box a): 123-45-6789", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Box 1 - Wages, tips, other compensation: $78,500.00", ln=True)
    pdf.cell(100, 10, txt="Box 2 - Federal income tax withheld: $12,450.00", ln=True)
    pdf.cell(100, 10, txt="Box 3 - Social Security wages: $78,500.00", ln=True)
    pdf.cell(100, 10, txt="Box 4 - Social Security tax withheld: $4,867.00", ln=True)
    pdf.cell(100, 10, txt="Box 5 - Medicare wages and tips: $78,500.00", ln=True)
    pdf.cell(100, 10, txt="Box 6 - Medicare tax withheld: $1,138.25", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Tax Year: 2025", ln=True)
    
    output_path = os.path.join(output_dir, "w2_sample.pdf")
    pdf.output(output_path)
    print(f"Created: {output_path}")


def create_1099_int_pdf():
    """Create a mock 1099-INT form PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    
    pdf.cell(200, 10, txt="Form 1099-INT Interest Income", ln=True, align="C")
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Payer's name: First National Bank", ln=True)
    pdf.cell(100, 10, txt="Payer's EIN: 98-7654321", ln=True)
    pdf.cell(100, 10, txt="Recipient's name: John Smith", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Box 1 - Interest income: $1,250.00", ln=True)
    pdf.cell(100, 10, txt="Box 2 - Early withdrawal penalty: $0.00", ln=True)
    pdf.cell(100, 10, txt="Box 3 - Interest on U.S. Treasury obligations: $0.00", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Tax Year: 2025", ln=True)
    
    output_path = os.path.join(output_dir, "1099_int_sample.pdf")
    pdf.output(output_path)
    print(f"Created: {output_path}")


def create_1099_nec_pdf():
    """Create a mock 1099-NEC form PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    
    pdf.cell(200, 10, txt="Form 1099-NEC Nonemployee Compensation", ln=True, align="C")
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Payer's name: Tech Consulting Inc", ln=True)
    pdf.cell(100, 10, txt="Payer's EIN: 45-6789012", ln=True)
    pdf.cell(100, 10, txt="Recipient's name: Jane Doe", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Box 1 - Nonemployee compensation: $15,750.00", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Tax Year: 2025", ln=True)
    
    output_path = os.path.join(output_dir, "1099_nec_sample.pdf")
    pdf.output(output_path)
    print(f"Created: {output_path}")


def create_1099_div_pdf():
    """Create a mock 1099-DIV form PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    
    pdf.cell(200, 10, txt="Form 1099-DIV Dividends and Distributions", ln=True, align="C")
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Payer's name: Investment Services LLC", ln=True)
    pdf.cell(100, 10, txt="Payer's EIN: 34-5678901", ln=True)
    pdf.cell(100, 10, txt="Recipient's name: Robert Johnson", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Box 1a - Total ordinary dividends: $3,200.00", ln=True)
    pdf.cell(100, 10, txt="Box 1b - Qualified dividends: $2,800.00", ln=True)
    pdf.cell(100, 10, txt="Box 2a - Total capital gain distributions: $0.00", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Tax Year: 2025", ln=True)
    
    output_path = os.path.join(output_dir, "1099_div_sample.pdf")
    pdf.output(output_path)
    print(f"Created: {output_path}")


def create_bank_statement_pdf():
    """Create a mock bank statement PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    
    pdf.cell(200, 10, txt="Bank Statement - Q1 2025", ln=True, align="C")
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Account: Business Checking", ln=True)
    pdf.cell(100, 10, txt="Account Number: XXXX1234", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Opening Balance: $45,230.50", ln=True)
    pdf.cell(100, 10, txt="Deposits: $125,890.00", ln=True)
    pdf.cell(100, 10, txt="Withdrawals: $98,450.00", ln=True)
    pdf.cell(100, 10, txt="Closing Balance: $72,670.50", ln=True)
    pdf.ln(10)
    
    pdf.cell(100, 10, txt="Tax Year: 2025", ln=True)
    
    output_path = os.path.join(output_dir, "bank_statement_q1.pdf")
    pdf.output(output_path)
    print(f"Created: {output_path}")


if __name__ == "__main__":
    print("Generating mock tax form PDFs...")
    create_w2_pdf()
    create_1099_int_pdf()
    create_1099_nec_pdf()
    create_1099_div_pdf()
    create_bank_statement_pdf()
    print("Mock tax forms generated successfully!")
