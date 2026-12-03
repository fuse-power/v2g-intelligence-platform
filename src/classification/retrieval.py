"""Conservative retrieval plan; caller supplies reviewed SQL mappings and date bounds."""
from src.classification.service import validate_result


def retrieval_plan(result, *, uncertain=False, date_from=None, date_to=None):
    result = validate_result(result)
    # The required response has no confidence field. Never manufacture one.
    return {
        'category_any': [] if uncertain else result['categories'],
        'tag_any': [] if uncertain else result['tags'],
        'jurisdiction': result['jurisdiction'],
        'time_intent': result['time_intent'],
        'date_from': date_from, 'date_to': date_to,
        'order_newest_first': result['time_intent'] == 'latest',
        'date_resolution_required': result['time_intent'] in ('as_of','range') and date_from is None and date_to is None,
        'prefer_primary': True,
        'retry_without_category_if_empty': True,
        'category_filter_enabled': bool(result['categories']) and not uncertain,
    }
