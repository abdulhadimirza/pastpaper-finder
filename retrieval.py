"""Public interface for question data, reviews and PDF exports."""

from functools import wraps

from model_review import (
    MAX_BATCH_SIZE,
    BatchFailure,
    Messages,
    PracticeResult,
    ReasoningEffort,
    ToolHandler,
    ToolProperties,
    TurnRunner,
    review_batch_number,
    string_list,
    submit,
    tool_definition,
)
from model_review import practice_pool as _practice_pool
from model_review import review_batch as _review_batch
from pdf_export import PDFExport, _number_pdf_pages, export_question_pdf
from question_data import (
    DEFAULT_SYLLABUS_PATH,
    Coverage,
    CoverageSelection,
    PaperOptions,
    Question,
    Questions,
    Syllabus,
    filter_papers,
    filter_syllabus_coverage,
    filter_variants,
    filter_years,
    load_questions,
    load_syllabus,
    parse_year_range,
    select_papers,
    select_variants,
)

__all__ = [
    "DEFAULT_SYLLABUS_PATH",
    "MAX_BATCH_SIZE",
    "BatchFailure",
    "Coverage",
    "CoverageSelection",
    "Messages",
    "PDFExport",
    "PaperOptions",
    "PracticeResult",
    "Question",
    "Questions",
    "ReasoningEffort",
    "Syllabus",
    "ToolHandler",
    "ToolProperties",
    "TurnRunner",
    "_number_pdf_pages",
    "export_question_pdf",
    "filter_papers",
    "filter_syllabus_coverage",
    "filter_variants",
    "filter_years",
    "load_questions",
    "load_syllabus",
    "parse_year_range",
    "practice_pool",
    "review_batch",
    "review_batch_number",
    "select_papers",
    "select_variants",
    "string_list",
    "submit",
    "tool_definition",
]


@wraps(_review_batch)
def review_batch(*args, **kwargs):
    """Review a batch using the public submission handler."""
    return _review_batch(*args, **kwargs, _submit=submit)


@wraps(_practice_pool)
def practice_pool(*args, **kwargs):
    """Review questions using the public batch reviewer."""
    return _practice_pool(*args, **kwargs, _review_batch=review_batch)
