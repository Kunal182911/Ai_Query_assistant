import logging
from datetime import datetime
from pathlib import Path

from django.template.loader import render_to_string
from xhtml2pdf import pisa

logger = logging.getLogger('reports')


def _format_number(value):
    if value is None:
        return ''
    try:
        return f'{float(value):,.2f}'
    except (TypeError, ValueError):
        return str(value)


def render_pdf_from_html(html_string, output_path):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "wb") as f:
        result = pisa.CreatePDF(src=html_string, dest=f)

    if result.err:
        raise Exception("PDF generation failed")

    return str(output_path)


def build_report_html(title: str, question: str, chart_base64: str | None = None,
                      insight_text: str = '', recommendations: str = '',
                      forecast_data: dict | None = None, timestamp: str | None = None) -> str:
    if timestamp is None:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    formatted_forecast = None
    if forecast_data:
        formatted_forecast = {
            'next_month_total': _format_number(forecast_data.get('next_month_total')),
            'next_month_lower': _format_number(forecast_data.get('next_month_lower')),
            'next_month_upper': _format_number(forecast_data.get('next_month_upper')),
            'confidence': forecast_data.get('confidence', ''),
            'method': forecast_data.get('method', ''),
        }

    return render_to_string('reports/report_template.html', {
        'title': title,
        'question': question,
        'chart_base64': chart_base64,
        'insight_text': insight_text or 'No insights generated.',
        'recommendations': recommendations or 'No recommendations.',
        'forecast_data': formatted_forecast,
        'timestamp': timestamp,
    })


def build_pdf(title: str, question: str, output_path: str | Path,
              chart_base64: str | None = None, insight_text: str = '',
              recommendations: str = '', forecast_data: dict | None = None,
              timestamp: str | None = None) -> dict:
    try:
        html = build_report_html(
            title=title,
            question=question,
            chart_base64=chart_base64,
            insight_text=insight_text,
            recommendations=recommendations,
            forecast_data=forecast_data,
            timestamp=timestamp,
        )
        pdf_path = render_pdf_from_html(html, output_path)

        logger.info(f"PDF generated: {pdf_path}")
        return {
            'success': True,
            'filename': Path(pdf_path).name,
            'path': pdf_path,
        }
    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
        return {
            'success': False,
            'error': str(e),
        }
