"""
PDF builder test: generate one PDF using xhtml2pdf and confirm it writes without error.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings
from reports.pdf_builder import build_pdf, build_report_html


def test_pdf_builder_writes_file():
    """Verify build_pdf creates a valid PDF file using xhtml2pdf."""
    html = build_report_html(
        title='Test Report',
        question='What were total sales?',
        insight_text='Sales increased by 10%.',
        recommendations='Focus on the North region.',
        forecast_data={
            'next_month_total': 12345.67,
            'method': 'prophet',
            'confidence': 'high',
            'next_month_lower': 12000.00,
            'next_month_upper': 12700.00,
        },
    )
    # Write inside MEDIA_ROOT (which is a temp dir during tests)
    out_path = os.path.join(settings.MEDIA_ROOT, 'reports', 'test_report.pdf')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    result = build_pdf(
        title='Test Report',
        question='What were total sales?',
        output_path=out_path,
        chart_base64=None,
        insight_text='Sales increased by 10%.',
        recommendations='Focus on the North region.',
        forecast_data={
            'next_month_total': 12345.67,
            'method': 'prophet',
            'confidence': 'high',
            'next_month_lower': 12000.00,
            'next_month_upper': 12700.00,
        },
    )
    assert result.get('success') is True, f"PDF build failed: {result.get('error')}"
    assert os.path.exists(out_path), f"PDF file not found at {out_path}"
    # Clean up
    os.remove(out_path)
    print('PDF builder test passed.')


if __name__ == '__main__':
    test_pdf_builder_writes_file()