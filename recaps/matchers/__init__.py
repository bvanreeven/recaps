from .f1 import F1Matcher
from .football import FootballMatcher

MATCHERS = {
    "football": FootballMatcher,
    "f1": F1Matcher,
}
