"""Title-only keyword comparator for evaluation, using the revised category vocabulary."""
import re
from src.classification.service import validate_result

RULES = {
 'POLICY_LEGISLATION':['policy','legislation','mandate','AFIR'],
 'REGULATORY_PROCEEDINGS':['docket','hearing','application','regulatory decision'],
 'TARIFFS_RATES':['tariff','rate','rates','demand charges','export compensation'],
 'FUNDING_INCENTIVES':['funding','grant','rebate','incentive'],
 'PROCUREMENT':['RFP','tender','procurement','contract award'],
 'UTILITY_PROGRAMS':['utility program','managed charging program','make-ready'],
 'STANDARDS_PROTOCOLS':['standard','ISO 15118','OCPP','OpenADR','certification'],
 'MARKET_GRID_OPERATIONS':['market rules','CAISO','IESO','AESO','ERCOT','load forecast'],
 'RESEARCH_REPORTS':['study','research','report','modelling','dataset'],
 'NEWS_UPDATES':['news','newsletter','press release','webinar','event']}


def classify_title(title):
    categories=[category for category,words in RULES.items() if any(
        re.search(r'(?<!\w)'+re.escape(word)+r'(?!\w)',title,re.I) for word in words)]
    return validate_result(dict(categories=categories,tags=[],jurisdiction=None,time_intent='none',
        rationale='Title-only keyword category baseline; tags and metadata are not predicted.'))
