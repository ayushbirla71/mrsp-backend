import pandas as pd
import openai
import re
import json
import time
import asyncio
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from functools import lru_cache
import logging
from collections import Counter
from django.conf import settings
import os
from dotenv import load_dotenv
from difflib import SequenceMatcher
import numpy as np

# Load environment variables from .env file
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class QAResult:
    """Data class for QA analysis results"""
    reason: str
    flag: bool
    flagged_columns: list = None  # List of column names that were flagged

    def __post_init__(self):
        if self.flagged_columns is None:
            self.flagged_columns = []


def normalize_colname(name: str) -> str:
    """Normalize column/question IDs for consistent matching - removes extra spaces"""
    import re
    # Remove brackets, convert to lowercase, strip outer spaces, and remove all extra spaces
    normalized = str(name).strip().replace("[", "").replace("]", "").lower()
    # Replace multiple spaces with single space
    normalized = re.sub(r'\s+', '', normalized)
    return normalized


def rephrase_questions_with_ai(question_map: Dict[str, str], rephrase_prompt: str, api_key: str) -> Dict[str, str]:
    """
    Use OpenAI to rephrase questions based on user prompt.

    Args:
        question_map: Dictionary of {question_id: question_text}
        rephrase_prompt: User's instructions for rephrasing
        api_key: OpenAI API key

    Returns:
        Dictionary of {question_id: rephrased_question_text}
    """
    try:
        import openai

        if not api_key:
            logger.warning("OpenAI API key not provided, skipping AI rephrasing")
            return question_map

        client = openai.OpenAI(api_key=api_key)

        # Prepare questions for rephrasing
        questions_text = "\n".join([f"{qid}: {qtext}" for qid, qtext in question_map.items()])

        # Create prompt for OpenAI
        system_prompt = """You are a helpful assistant that rephrases survey questions based on user instructions.
You will receive a list of questions in the format "QID: Question text" and instructions on how to rephrase them.
Return the rephrased questions in the exact same format: "QID: Rephrased question text"
Keep the QID exactly the same, only modify the question text.
Maintain the original meaning while applying the user's rephrasing instructions."""

        user_prompt = f"""Here are the questions to rephrase:

{questions_text}

Instructions for rephrasing:
{rephrase_prompt}

Please rephrase all questions according to the instructions above. Return them in the same format (QID: Question text)."""

        logger.info(f"🤖 Sending {len(question_map)} questions to OpenAI for rephrasing...")
        logger.info(f"📝 Rephrase prompt: {rephrase_prompt[:100]}...")

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0
        )

        rephrased_text = response.choices[0].message.content.strip()
        logger.info(f"✅ Received rephrased questions from OpenAI")

        # Parse the rephrased questions
        rephrased_map = {}
        for line in rephrased_text.split("\n"):
            line = line.strip()
            if ":" in line:
                qid, qtext = line.split(":", 1)
                qid = qid.strip()
                qtext = qtext.strip()
                if qid in question_map:  # Only keep valid QIDs
                    rephrased_map[qid] = qtext

        # Fallback: if parsing failed, return original
        if len(rephrased_map) == 0:
            logger.warning("Failed to parse rephrased questions, using original")
            return question_map

        logger.info(f"📝 Successfully rephrased {len(rephrased_map)}/{len(question_map)} questions")

        # Log a sample of rephrased questions
        sample_count = min(3, len(rephrased_map))
        for idx, (qid, qtext) in enumerate(list(rephrased_map.items())[:sample_count]):
            logger.info(f"  {qid}: {question_map[qid][:50]}... → {qtext[:50]}...")

        return rephrased_map

    except Exception as e:
        logger.error(f"Error in AI rephrasing: {e}")
        logger.warning("Falling back to original questions")
        return question_map


def load_question_map(file_path: str, sheet_name: str = "Datamap", custom_rephrase_prompt: str = None, api_key: str = None) -> Dict[str, str]:
    """
    Load and process question mappings from Excel Datamap sheet.
    Filters to include only genuine questions and stores both original and rephrased versions.

    Args:
        file_path: Path to Excel file
        sheet_name: Name of sheet containing questions (default: "Datamap")
        custom_rephrase_prompt: Optional user prompt for AI-based rephrasing
        api_key: Optional OpenAI API key for AI-based rephrasing

    Returns:
        Dictionary of {question_id: question_text}
    """
    try:
        df_que = pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl")

        # Define question indicators
        wh_words = ("what", "when", "where", "which", "who", "why", "how")
        helping_verbs = (
            "is", "are", "am", "was", "were",
            "do", "does", "did",
            "can", "could", "shall", "should", "will", "would",
            "have", "has", "had", "may", "might", "must"
        )

        def is_real_question(qtext: str) -> bool:
            """Check if text is a genuine question"""
            text = qtext.strip().lower()

            # Check if ends with question mark
            if text.endswith("?"):
                return True

            # Check if first word is a question word or helping verb
            words = text.split()
            first_word = words[0] if words else ""
            if first_word in wh_words or first_word in helping_verbs:
                return True

            # Check for common question patterns
            if "please specify" in text:
                return True
            if "can you" in text or "could you" in text:
                return True
            if "explain" in text or "describe" in text or "clarify" in text:
                return True

            # Exclude non-question labels (like "Apple (iOS)", "Samsung (Android)")
            # These are typically short and don't contain question indicators
            if len(text) < 20 and not any(word in text for word in ["what", "why", "how", "which", "when", "where", "who"]):
                return False

            return False

        def rephrase_question(qtext: str) -> str:
            """Rephrase question to improve clarity and consistency (default rephrasing)"""
            # Remove redundant suffixes
            rephrased = qtext.replace(" - Other - please specify", " - Other")

            # Additional rephrasing rules can be added here
            # Example: Standardize common patterns
            rephrased = rephrased.strip()

            return rephrased

        q_map = {}
        for _, row in df_que.iterrows():
            text = str(row[0])
            if ":" in text:
                qid, qtext = text.split(":", 1)
                qid, qtext = qid.strip(), qtext.strip()

                if is_real_question(qtext):
                    # Store rephrased version in the same q_map
                    rephrased_qtext = rephrase_question(qtext)
                    q_map[qid] = rephrased_qtext

        logger.info(f"Loaded {len(q_map)} real question mappings from Datamap")

        # Apply custom AI-based rephrasing if requested
        if custom_rephrase_prompt and api_key and q_map:
            logger.info(f"🔄 Applying custom AI rephrasing...")
            q_map = rephrase_questions_with_ai(q_map, custom_rephrase_prompt, api_key)

        print(q_map)
        return q_map

    except Exception as e:
        logger.error(f"Failed to load question map: {e}")
        return {}


class QAAnalyzer:
    """Enhanced QA Analysis with improved gibberish and nonsensical detection"""
    def __init__(self, api_key: str, batch_size: int = 10, question_map: Optional[Dict[str, str]] = None):
        if not api_key:
            raise ValueError("API key is required for QAAnalyzer")

        logger.info(f"Initializing QAAnalyzer with API key: {api_key[:20]}...")

        try:
            self.client = openai.OpenAI(api_key=api_key)
            # Test the API key with a simple call
            logger.info("Testing OpenAI API connection...")
            test_response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": "test"}],
                max_tokens=5,
                timeout=10
            )
            logger.info("✅ OpenAI API connection successful!")
        except Exception as e:
            logger.error(f"❌ Failed to initialize OpenAI client: {e}")
            raise

        self.batch_size = batch_size
        self.question_map = question_map if question_map else {}
        self.text_cleaner = re.compile(r"[^a-zA-Z0-9\s.,!?'-]")
        self.vowel_pattern = re.compile(r"[aeiou]")
        self._fraud_rows = set()
        self._fraud_groups_record_ids = {}  # Store fraud groups with Record IDs
        self._position_to_fraud_group = {}  # Map each position to its fraud group Record IDs
        self._position_to_record_id = {}  # Store position to Record ID mapping
        self._existing_cols = []
        self._translation_cache = {}
        self._df = None  # Store reference to dataframe being analyzed

        # Common English words for context validation
        self.common_words = {
            'the', 'be', 'to', 'of', 'and', 'a', 'in', 'that', 'have', 'i',
            'it', 'for', 'not', 'on', 'with', 'he', 'as', 'you', 'do', 'at',
            'this', 'but', 'his', 'by', 'from', 'they', 'we', 'say', 'her', 'she',
            'or', 'an', 'will', 'my', 'one', 'all', 'would', 'there', 'their', 'what'
        }

        logger.info(f"QAAnalyzer initialized successfully with {len(self.question_map)} questions")

    def _detect_language(self, text: str) -> str:
        """Detect if text is in English or another language"""
        if not isinstance(text, str) or len(text.strip()) < 3:
            return "en"
        
        # Simple heuristic: check for non-Latin characters
        non_latin = re.findall(r'[^\x00-\x7F]+', text)
        if non_latin:
            return "non-en"
        
        # Check for common English words
        common_english = ['the', 'is', 'are', 'and', 'or', 'to', 'in', 'for', 'of', 'on', 'at', 'with']
        words = text.lower().split()
        english_word_count = sum(1 for word in words if word in common_english)
        
        # If less than 10% are common English words and text is mostly alphabetic
        if len(words) > 3 and english_word_count / len(words) < 0.1:
            alpha_chars = sum(1 for c in text if c.isalpha())
            if alpha_chars / len(text) > 0.5:
                return "non-en"
        
        return "en"

    async def _translate_text(self, text: str) -> Tuple[str, str]:
        """
        Translate non-English text to English
        Returns: (translated_text, original_text)
        """
        if text in self._translation_cache:
            return self._translation_cache[text]
        
        try:
            response = await asyncio.to_thread(
                self.client.chat.completions.create,
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a translator. Translate the given text to English. Return ONLY the translated text, nothing else."},
                    {"role": "user", "content": f"Translate this to English: {text}"}
                ],
                temperature=0.3,
                max_tokens=500,
                timeout=20
            )
            translated = response.choices[0].message.content.strip()
            self._translation_cache[text] = (translated, text)
            return translated, text
        except Exception as e:
            logger.warning(f"Translation failed: {e}")
            return text, text

    async def _translate_batch(self, texts: List[str]) -> Dict[str, str]:
        """Translate multiple texts efficiently"""
        translations = {}
        non_english_texts = []
        
        for text in texts:
            lang = self._detect_language(text)
            if lang == "non-en":
                non_english_texts.append(text)
            else:
                translations[text] = text
        
        if non_english_texts:
            tasks = [self._translate_text(text) for text in non_english_texts]
            results = await asyncio.gather(*tasks)
            for translated, original in results:
                translations[original] = translated
        
        return translations

    @lru_cache(maxsize=1000)
    def _clean_text_cached(self, text: str) -> str:
        if not text:
            return ""
        return self.text_cleaner.sub("", text).strip().lower()

    def _is_word_gibberish(self, word: str) -> bool:
        """
        Check if a single word is gibberish.
        Returns True if the word appears to be random/nonsensical.
        """
        if len(word) < 3:
            return False  # Short words are hard to judge

        word_lower = word.lower()

        # Remove repeated characters to get root word
        compressed = re.sub(r'(.)\1+', r'\1', word_lower)

        # FIRST: Check common words whitelist to avoid false positives
        common_valid_words = {
            'good', 'cool', 'bad', 'nice', 'love', 'hate', 'like', 'want', 'need', 'know',
            'think', 'feel', 'look', 'make', 'take', 'give', 'come', 'work', 'play', 'help',
            'show', 'move', 'live', 'turn', 'call', 'keep', 'hold', 'find', 'tell', 'ask',
            'seem', 'feel', 'try', 'leave', 'hand', 'high', 'every', 'near', 'add', 'food',
            'between', 'own', 'below', 'country', 'plant', 'last', 'school', 'father', 'keep',
            'tree', 'never', 'start', 'city', 'earth', 'eye', 'light', 'thought', 'head',
            'under', 'story', 'saw', 'left', 'dont', 'few', 'while', 'along', 'might', 'close',
            'something', 'seem', 'next', 'hard', 'open', 'example', 'begin', 'life', 'always',
            'those', 'both', 'paper', 'together', 'got', 'group', 'often', 'run', 'important',
            'until', 'children', 'side', 'feet', 'car', 'mile', 'night', 'walk', 'white', 'sea',
            'began', 'grow', 'took', 'river', 'four', 'carry', 'state', 'once', 'book', 'hear',
            'stop', 'without', 'second', 'later', 'miss', 'idea', 'enough', 'eat', 'face', 'watch',
            'far', 'indian', 'real', 'almost', 'let', 'above', 'girl', 'sometimes', 'mountain',
            'cut', 'young', 'talk', 'soon', 'list', 'song', 'being', 'leave', 'family', 'body',
            'music', 'color', 'stand', 'sun', 'questions', 'fish', 'area', 'mark', 'dog', 'horse',
            'birds', 'problem', 'complete', 'room', 'knew', 'since', 'ever', 'piece', 'told', 'usually',
            'didn', 'friends', 'easy', 'heard', 'order', 'red', 'door', 'sure', 'become', 'top',
            'ship', 'across', 'today', 'during', 'short', 'better', 'best', 'however', 'low', 'hours',
            'black', 'products', 'happened', 'whole', 'measure', 'remember', 'early', 'waves', 'reached',
            'listen', 'wind', 'rock', 'space', 'covered', 'fast', 'several', 'hold', 'himself', 'toward',
            'five', 'step', 'morning', 'passed', 'vowel', 'true', 'hundred', 'against', 'pattern', 'numeral',
            'table', 'north', 'slowly', 'money', 'map', 'farm', 'pulled', 'draw', 'voice', 'seen', 'cold',
            'cried', 'plan', 'notice', 'south', 'sing', 'war', 'ground', 'fall', 'king', 'town', 'unit',
            'figure', 'certain', 'field', 'travel', 'wood', 'fire', 'upon', 'none', 'taste', 'some',
            'thing', 'place', 'back', 'way', 'even', 'just', 'now', 'any', 'only', 'very', 'after',
            'well', 'also', 'where', 'why', 'how', 'when', 'who', 'what', 'which', 'there', 'here',
            'then', 'than', 'them', 'more', 'most', 'much', 'many', 'such', 'same', 'other', 'each',
            'all', 'some', 'both', 'few', 'more', 'most', 'other', 'some', 'such', 'through', 'over',
            'before', 'after', 'above', 'below', 'between', 'under', 'again', 'further', 'then', 'once',
            # Common words with low vowel ratios that should NOT be flagged as gibberish
            'things', 'strength', 'strengths', 'lengths', 'months', 'depths', 'widths', 'births',
            'worlds', 'words', 'works', 'forms', 'turns', 'burns', 'learns', 'returns', 'concerns',
            'patterns', 'problems', 'systems', 'moments', 'movements', 'governments', 'developments',
            'statements', 'treatments', 'agreements', 'requirements', 'improvements', 'arrangements',
            'child', 'children', 'childhood', 'childish', 'spring', 'string', 'strong', 'wrong',
            'bring', 'brought', 'thought', 'fought', 'taught', 'caught', 'bought', 'sought',
            'right', 'might', 'sight', 'light', 'fight', 'tight', 'bright', 'flight', 'slight',
            'world', 'word', 'work', 'worth', 'worst', 'worship', 'workshop', 'workforce'
        }

        if compressed in common_valid_words or word_lower in common_valid_words:
            return False  # Known valid word

        # SECOND: Check for common English word patterns to avoid false positives
        # If word ends with common suffixes, it's likely valid
        common_endings = ['ing', 'ed', 'er', 'est', 'ly', 'ness', 'ment', 'tion', 'sion',
                         'ful', 'less', 'ish', 'ous', 'ive', 'able', 'ible', 'al', 'ial',
                         'th', 'sh', 'ch', 'nk', 'nd', 'nt', 'st', 'ds', 'ts', 'ks', 'ld']
        for ending in common_endings:
            if compressed.endswith(ending) and len(compressed) > len(ending) + 1:
                # Has common ending, likely a real word - don't flag as gibberish
                # But still check if the root part looks gibberish
                root = compressed[:-len(ending)]
                if len(root) >= 2:
                    # Check if root has reasonable vowel ratio
                    root_vowels = len(re.compile(r'[aeiouäöüàáâãäåèéêëìíîïòóôõöùúûü]', re.IGNORECASE).findall(root))
                    root_consonants = len(re.findall(r'[bcdfghjklmnpqrstvwxyz]', root))
                    root_total = root_vowels + root_consonants
                    if root_total > 0:
                        root_vowel_ratio = root_vowels / root_total
                        if root_vowel_ratio >= 0.20:  # Root has decent vowel ratio (lowered from 0.25)
                            return False  # Likely a real word

        # Count vowels and consonants
        vowels = len(self.vowel_pattern.findall(compressed))
        consonants = len(re.findall(r'[bcdfghjklmnpqrstvwxyz]', compressed))
        total_letters = vowels + consonants

        if total_letters == 0:
            return True

        # Check for gibberish patterns in single word:
        # 1. No vowels at all (except common abbreviations)
        if vowels == 0 and len(compressed) > 2:
            return True

        # 2. Extremely low vowel ratio (< 20% for words 4+ chars, < 25% for words 5+ chars)
        vowel_ratio = vowels / total_letters if total_letters > 0 else 0
        if len(compressed) >= 5 and vowel_ratio < 0.25:
            return True
        if len(compressed) == 4 and vowel_ratio < 0.20:
            return True

        # 3. Long consonant clusters (4+ consonants in a row for words 5+ chars)
        if len(compressed) >= 5 and re.search(r'[bcdfghjklmnpqrstvwxyz]{4,}', compressed):
            return True

        # 4. Repetitive patterns within the word (e.g., "isiw", "iwiwis", "jsiss")
        # Check for 2-char patterns repeated 2+ times
        if re.search(r'([a-z]{2})\1{1,}', compressed):  # 2+ reps of 2-char pattern (e.g., "isis", "iwiwis")
            return True

        # 5. Same letter appears in alternating positions (e.g., "skak"=s_a_, "didj"=d_d_, "ejje"=e__e)
        if len(compressed) == 4:
            # Check patterns: abab, abcb, abca
            if compressed[0] == compressed[2]:  # First and third same (e.g., "skak", "didj")
                return True
            if compressed[1] == compressed[3]:  # Second and fourth same (e.g., "ejje")
                return True

        # 6. Triple same consonants or vowels (e.g., "ooo", "jjj", "eee")
        if re.search(r'([bcdfghjklmnpqrstvwxyz])\1{2,}', word_lower):
            return True

        # Check for double consonants in middle of word (unusual pattern like "ejjd", "Ddjdj")
        # But allow common double consonants: ll, ss, tt, ff, pp, mm, nn, rr, dd, gg, bb, cc, zz
        unusual_double_consonants = re.findall(r'([jkqvwxyz])\1', word_lower)
        if unusual_double_consonants:
            # Found unusual double consonants like jj, kk, qq, vv, ww, xx, yy, zz
            return True

        # Check for double/triple vowels in unusual patterns
        if re.search(r'([aeiou])\1{2,}', word_lower):
            # Triple vowels - likely gibberish unless it's emphasis
            if not re.match(r'^(o+h*|a+h+|u+h+|s+o+)$', word_lower):
                return True

        # Check for unusual double vowel patterns (not oo, ee which are common)
        if re.search(r'(aa|ii|uu)', word_lower):
            # But allow some common words with these patterns
            if not re.match(r'^(aardvark|skiing|vacuum)$', word_lower):
                return True

        # Check for vowel at end followed by same vowel (e.g., "ooa")
        if re.search(r'([aeiou])\1[a-z]$', word_lower):
            # Pattern like "ooa", "eea" - unusual
            return True

        # 7. Mixed letters and numbers in a single word (e.g., "0", "Ddjdj")
        if re.search(r'\d', word) and re.search(r'[a-zA-Z]', word):
            # Allow common patterns like "Q1", "2nd", "3rd", etc.
            if not re.match(r'^[A-Z]\d+$|^\d+(st|nd|rd|th)$', word):
                return True

        # 8. Unusual consonant-vowel patterns (too many consonants clustered)
        # Count consonant clusters of 3+
        consonant_clusters = len(re.findall(r'[bcdfghjklmnpqrstvwxyz]{3,}', compressed))
        if consonant_clusters >= 2:  # Multiple 3+ consonant clusters
            return True

        # 9. Unusual letter combinations that rarely appear in real words
        # Check for uncommon starting combinations
        if len(compressed) >= 4:
            # Unusual starts: js, jd, ks, kd, etc. (but NOT common ones like "th", "sh", "ch", "wh")
            if re.match(r'^(js|jd|jk|jx|jz|ks|kd|kx|kz|xs|xd|xk|zs|zd|zk)', compressed):
                return True

        return False

    def _is_gibberish(self, text: str) -> bool:
        """
        Enhanced gibberish detector using word-level analysis.
        Checks if MOST words in the sentence are gibberish.
        Does NOT flag misspellings or typos - only keyboard mashing and nonsense patterns.
        """
        if not isinstance(text, str):
            return False

        original_text = text.strip()
        if len(original_text) < 3:
            return False

        # Split into words
        words = original_text.split()
        if not words:
            return False

        # For single words, use word-level gibberish detection
        if len(words) == 1:
            return self._is_word_gibberish(words[0])

        # For multi-word text, check if MOST words are gibberish
        gibberish_count = 0
        total_words = 0

        for word in words:
            # Skip very short words (1-2 chars) - they're hard to judge
            if len(word) <= 2:
                continue

            total_words += 1
            if self._is_word_gibberish(word):
                gibberish_count += 1

        # If we have no words to check (all were too short), not gibberish
        if total_words == 0:
            return False

        # Flag as gibberish if MORE THAN 50% of words are gibberish
        gibberish_ratio = gibberish_count / total_words
        if gibberish_ratio > 0.5:
            return True

        # Clean text for sentence-level analysis
        t = self._clean_text_cached(original_text).replace(" ", "").lower()
        if not t:
            return False
        
        # --- DEFINITIVE GIBBERISH PATTERNS ---
        
        # 1. Keyboard mashing patterns (DEFINITIVE gibberish)
        keyboard_patterns = [
            'qwerty', 'asdf', 'zxcv', 'qazwsx', 'zaqxsw', 'mnbvcxz', 'poiuytrewq',
            'lkjhgfdsa', 'plokijuhygtfrdes', 'wertyui', 'sdfghjk', 'xcvbnm'
        ]
        for pattern in keyboard_patterns:
            if len(pattern) > 5 and (pattern in t or pattern[::-1] in t):
                return True  # Definitive gibberish
        
        # 2. Same character repeated excessively ONLY if root word is nonsense
        # Check if removing repetitions leaves a valid-looking word
        if re.search(r'(.)\1{5,}', original_text):
            # Remove all repetitions to get root word
            root_word = re.sub(r'(.)\1+', r'\1', original_text.lower())
            vowel_count_root = len(self.vowel_pattern.findall(root_word))
            # If root has vowels and is pronounceable, it's emphasis (NOT gibberish)
            if len(root_word) >= 3 and vowel_count_root >= 1:
                # Example: "Loveeeeeee" -> "love" (has vowels, pronounceable)
                pass  # Don't flag as gibberish
            else:
                # Example: "hhhhhhh" -> "h" (no vowels, gibberish)
                return True
        
        # 3. Two-character pattern repetition (e.g., "dhdhdhdhd", "dbdbdbdb")
        # Catches "Hdhshdhshshdhdhdhdhdhdhdbdbdshdbdb" patterns
        if re.search(r'([a-z]{2})\1{4,}', t):  # 5+ repetitions of 2-char pattern
            return True
        
        # 4. Three-character pattern repetition (e.g., "xaxaxaxa", "jejejeje")
        if re.search(r'([a-z]{3})\1{3,}', t):  # 4+ repetitions of 3-char pattern
            return True
        
        # 5. Random alphanumeric strings with mixed letters and numbers
        # Catches "yqn9zy10rvdgd41c" and "0Uc6WCUAr4yhYwT7NwIUsc" patterns
        if len(original_text) > 10:
            alpha_count = sum(c.isalpha() for c in original_text)
            digit_count = sum(c.isdigit() for c in original_text)
            # If text has both letters and numbers mixed throughout
            if digit_count >= 3 and alpha_count >= 5:
                # Check if it's a random pattern (not a code or ID format)
                # Look for alternating patterns or scattered digits
                has_scattered_digits = bool(re.search(r'[a-zA-Z]+\d+[a-zA-Z]+\d+', original_text))
                if has_scattered_digits:
                    # Check vowel ratio - random strings have abnormal vowel distribution
                    vowel_count = len(self.vowel_pattern.findall(t))
                    if vowel_count / len(t) < 0.20:  # Less than 20% vowels
                        return True
        
        # 6. Mixed case random strings (e.g., "Ejdjdnbzhdhdhdhdhd")
        # Long strings with random capitalization and low vowels
        if len(original_text) > 12:
            upper_count = sum(c.isupper() for c in original_text)
            lower_count = sum(c.islower() for c in original_text)
            # Has mixed case (not just Title Case)
            if upper_count >= 2 and lower_count >= 8:
                vowel_count = len(self.vowel_pattern.findall(t))
                char_count = len(t)
                # Very low vowel ratio indicates gibberish
                if vowel_count / char_count < 0.15:  # Less than 15% vowels
                    # Also check for consonant clusters
                    if re.search(r'[bcdfghjklmnpqrstvwxyz]{5,}', t):
                        return True
        
        # 7. Extremely long consonant sequences (7+ consonants) - no real word has this
        if re.search(r'[bcdfghjklmnpqrstvwxyz]{7,}', t):
            return True
        
        # 8. Words with excessive consonant clusters combined with pattern repetition
        # Catches things like "Ejdjdnbzhdhdhdhdhd" - has both clusters AND repetition
        consonant_cluster_count = len(re.findall(r'[bcdfghjklmnpqrstvwxyz]{4,}', t))
        if consonant_cluster_count >= 2:  # Multiple consonant clusters
            # Also has some repetition pattern
            if re.search(r'([a-z]{2})\1{2,}', t):  # Even 3+ reps of 2-char pattern
                return True

        # That's it! Only flag DEFINITIVE gibberish, not misspellings or emphasis
        return False

    def _contains_profanity(self, text: str) -> bool:
        """Detect profanity in text including censored versions"""
        if not isinstance(text, str):
            return False
        
        text_lower = text.lower()
        
        profanity_list = {
            "damn", "hell", "shit", "fuck", "bitch", "bastard", "asshole",
            "crap", "dick", "piss", "slut", "whore", "fag", "cunt", "nigger",
            "motherfucker", "cocksucker", "twat", "pussy"
        }
        
        for bad_word in profanity_list:
            if re.search(rf'\b{re.escape(bad_word)}\b', text_lower):
                return True
        
        # Detect censored profanity (f*ck, sh!t, a$$, etc.)
        if re.search(r'(f[\W_]*[\*#@!]+[\W_]*[uc]k|s[\W_]*[\*#@!]+[\W_]*t|a[\W_]*[\$@]+[\W_]*s)', text_lower):
            return True
        
        return False

    def _fast_quality_check(self, text: str, check_language: bool = True) -> Optional[List[str]]:
        """
        Detect quality issues - ONLY flags truly problematic content
        Does NOT flag spelling errors or typos if the text makes sense
        """
        if not isinstance(text, str) or len(text.strip()) < 2:
            return ["Empty/Invalid"]

        text_clean = self._clean_text_cached(text)
        if not text_clean:
            return ["Empty/Invalid"]

        text_clean = re.sub(r"\s+", " ", text_clean).strip().lower()
        issues = []

        # GIBBERISH — comprehensive detection (but allows misspellings)
        if self._is_gibberish(text):
            issues.append("Gibberish")

        # IDENTICAL — repeated sentences
        sentences = [s.strip() for s in re.split(r"[.!?]", text_clean) if s.strip()]
        if len(sentences) > 1:
            for i in range(1, len(sentences)):
                if sentences[i] == sentences[i - 1]:
                    issues.append("Identical")
                    break

        # PROFANITY detection
        if self._contains_profanity(text):
            issues.append("Profanity")

        # REPETITIVE ratio - only flag if EXTREMELY repetitive
        words = text_clean.split()
        if len(words) > 5:  # Need at least 6 words
            unique_ratio = len(set(words)) / len(words)
            if unique_ratio < 0.4:  # Less than 40% unique words (very repetitive)
                issues.append("Repetitive")

        # NOTE: We do NOT check for spelling errors
        # Misspellings are allowed as long as text makes sense

        return list(set(issues)) if issues else None
    
    def _translate_text_sync(self, text: str) -> Tuple[str, str]:
        """
        Synchronous wrapper for translation
        Returns: (translated_text, original_text)
        """
        if not isinstance(text, str) or len(text.strip()) < 3:
            return text, text

        lang = self._detect_language(text)
        if lang == "en":
            return text, text

        if text in self._translation_cache:
            return self._translation_cache[text]

        try:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a translator. Translate the given text to English. Return ONLY the translated text, nothing else."},
                    {"role": "user", "content": f"Translate this to English: {text}"}
                ],
                temperature=0.3,
                max_tokens=500,
                timeout=20
            )
            translated = response.choices[0].message.content.strip()
            self._translation_cache[text] = (translated, text)
            logger.info(f"Translated: '{text[:50]}...' -> '{translated[:50]}...'")
            return translated, text
        except Exception as e:
            logger.warning(f"Translation failed for '{text[:50]}...': {e}")
            return text, text

    def _translate_batch_sync(self, texts: List[str]) -> Dict[str, str]:
        """
        Translate multiple texts in a single API call for speed.
        Returns: dict mapping original_text -> translated_text
        """
        translations = {}
        texts_to_translate = []

        # Filter texts that need translation
        for text in texts:
            if not isinstance(text, str) or len(text.strip()) < 3:
                translations[text] = text
                continue

            lang = self._detect_language(text)
            if lang == "en":
                translations[text] = text
                continue

            if text in self._translation_cache:
                translations[text] = self._translation_cache[text][0]
                continue

            texts_to_translate.append(text)

        # If no texts need translation, return early
        if not texts_to_translate:
            return translations

        # Batch translate all texts in one API call
        try:
            # Create numbered list for batch translation
            batch_text = "\n".join([f"{i+1}. {text}" for i, text in enumerate(texts_to_translate)])

            logger.info(f"🌐 Batch translating {len(texts_to_translate)} texts...")

            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a translator. Translate each numbered item to English. Return ONLY the translations in the same numbered format, nothing else."},
                    {"role": "user", "content": f"Translate these to English:\n{batch_text}"}
                ],
                temperature=0.3,
                max_tokens=2000,
                timeout=30
            )

            result_text = response.choices[0].message.content.strip()

            # Add small delay after translation API call
            time.sleep(0.3)

            # Parse numbered results
            lines = result_text.split('\n')
            for i, original_text in enumerate(texts_to_translate):
                # Look for line starting with the number
                expected_prefix = f"{i+1}."
                matching_line = None
                for line in lines:
                    if line.strip().startswith(expected_prefix):
                        matching_line = line.strip()[len(expected_prefix):].strip()
                        break

                if matching_line:
                    translations[original_text] = matching_line
                    self._translation_cache[original_text] = (matching_line, original_text)
                    logger.info(f"  ✅ Translated: '{original_text[:40]}...' -> '{matching_line[:40]}...'")
                else:
                    # Fallback: use original text if parsing failed
                    translations[original_text] = original_text
                    logger.warning(f"  ⚠️ Failed to parse translation for: '{original_text[:40]}...'")

            logger.info(f"✅ Batch translation complete: {len(translations)} texts processed")

        except Exception as e:
            logger.error(f"❌ Batch translation failed: {e}")
            # Fallback: use original texts
            for text in texts_to_translate:
                translations[text] = text

        return translations

    def _create_optimized_prompt(self, qa_pairs: List[str], sample_cols: List[str], question_context: Dict[str, str]) -> str:
        """
        Enhanced prompt focusing on topic relevance and nonsensical detection
        Does NOT flag AI-produced content unless EXTREMELY obvious with multiple strong indicators
        """
        col1 = sample_cols[0] if len(sample_cols) > 0 else "Column1"
        col2 = sample_cols[1] if len(sample_cols) > 1 else "Column2"
        
        question_list = []
        for col, question_text in question_context.items():
            question_list.append(f"- {col}: {question_text}")
        
        questions_section = "\n".join(question_list[:25])
        
        return f"""You are a survey quality analyst. Your task is to identify problematic responses.

=== IMPORTANT: All non-English responses have been pre-translated to English ===
DO NOT flag responses as "non-English" or "language issues" - they are already translated.
Focus ONLY on content quality, not language detection.

=== SURVEY QUESTIONS ===
{questions_section}

=== YOUR ANALYSIS PROCESS ===

STEP 1: UNDERSTAND QUESTION TOPICS
For each question, identify:
- The PRIMARY TOPIC being asked about
- The EXPECTED ANSWER TYPE (opinion, experience, factual, etc.)
- Any FOLLOW-UP RELATIONSHIPS to other questions

STEP 2: ANALYZE EACH RESPONSE
For each answer, determine if it has quality issues:

**NONSENSICAL** - Flag ONLY if the answer:
- Discusses a COMPLETELY DIFFERENT TOPIC than the question asks
- Provides information UNRELATED to what was asked
- Gives an answer about Topic X when asked about Topic Y
- Example: Question about "favorite food" → Answer about "car maintenance"

DO NOT FLAG as Nonsensical if:
- Answer is short but relevant (even single words can be valid answers)
- Answer has awkward phrasing from translation but is on-topic
- Answer makes ANY attempt to address the question
- You see ANY text in the answer field - it is NOT empty

**GIBBERISH** - Flag if the answer contains:
- Random character sequences (e.g., "asdfgh", "qwerty123")
- Keyboard mashing patterns
- Repeated character patterns without meaning (e.g., "dhdhdhdhd")
- No coherent words or structure

**PROFANITY** - Flag if answer contains:
- Inappropriate or offensive language
- Swear words or vulgar terms

**AI-PRODUCED** - DO NOT FLAG unless answer shows ALL of these:
1. Extremely formal/robotic corporate language
2. Uses multiple AI clichés like "delve into", "it's worth noting", "multifaceted", "paradigm"
3. Completely lacks ANY personal voice or specificity
4. Sounds like a template or generated text

CRITICAL: DO NOT flag as AI-produced if:
- The answer makes sense and is on-topic
- It contains spelling errors (AI rarely makes spelling mistakes)
- It's generic but sounds human-written
- It has personal pronouns or natural language
- It's just well-written or articulate
- You have ANY doubt - default to "Human-written"

=== CRITICAL RULES ===
1. An answer is "Nonsensical" ONLY if it discusses a COMPLETELY DIFFERENT TOPIC
2. DO NOT flag for language/translation issues - all text is already in English
3. Awkward phrasing from translation is NOT "Nonsensical" - check TOPIC match only
4. Short answers (even 1-2 words) are VALID if they address the question
5. If you see text in the answer field, it is NOT empty - do not say "provides no answer"
6. Well-written answers are NOT AI-produced
7. Generic answers are NOT AI-produced unless EXTREMELY robotic
8. Spelling errors suggest HUMAN writing, not AI
9. On-topic answers should NOT be flagged even if generic or brief
10. When in doubt, ALWAYS choose "Human-written"
11. Ignore column names - focus only on answer content
12. ONLY flag AI-produced if you are 95%+ confident with multiple strong indicators

=== OUTPUT FORMAT ===
Return ONLY valid JSON:
{{"Row1": {{"{col1}": {{"category": "Nonsensical", "reason": "Discusses cars instead of food preferences"}}}}, "Row2": {{"{col2}": {{"category": "Human-written", "reason": "Valid on-topic response"}}}}}}

=== RESPONSES TO ANALYZE ===
{chr(10).join(qa_pairs[:25])}"""

    async def _openai_analyze_batch(self, qa_pairs: List[str], sample_cols: List[str], question_context: Dict[str, str]) -> Dict:
        """Analyze batch with enhanced error handling and rate limiting"""
        if not qa_pairs:
            logger.warning("No QA pairs to analyze")
            return {}

        logger.info(f"🔍 Analyzing batch of {len(qa_pairs)} QA pairs with OpenAI API...")

        max_retries = 3
        for attempt in range(max_retries):
            try:
                prompt = self._create_optimized_prompt(qa_pairs, sample_cols, question_context)
                logger.info(f"📤 Sending request to OpenAI API (attempt {attempt + 1}/{max_retries})...")

                response = self.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2,  # Lower temperature for more consistent results
                    top_p=0.95,
                    seed=42,
                    max_tokens=2000,
                    timeout=45
                )

                logger.info(f"✅ Received response from OpenAI API")
                result_text = response.choices[0].message.content.strip()
                logger.debug(f"Raw response (first 200 chars): {result_text[:200]}")

                # Clean JSON extraction
                clean_text = re.sub(r"^```(?:json)?|```$", "", result_text, flags=re.IGNORECASE | re.MULTILINE).strip()
                match = re.search(r"\{.*\}", clean_text, re.DOTALL)
                if match:
                    clean_text = match.group(0)

                try:
                    parsed = json.loads(clean_text)
                    logger.info(f"✅ Successfully parsed JSON response with {len(parsed)} rows")

                    # Add small delay after successful API call to avoid rate limiting
                    await asyncio.sleep(1)

                    return parsed
                except json.JSONDecodeError:
                    parsed = json.loads(result_text)
                    logger.info(f"✅ Successfully parsed JSON response (fallback) with {len(parsed)} rows")

                    # Add small delay after successful API call to avoid rate limiting
                    await asyncio.sleep(1)

                    return parsed

            except json.JSONDecodeError as je:
                logger.warning(f"⚠️ JSON parse error on attempt {attempt + 1}: {je}")
                logger.warning(f"Response text: {result_text[:500]}")
                if attempt == max_retries - 1:
                    logger.error("❌ Failed to parse JSON after all retries")
                    return {}
                # Wait before retry
                await asyncio.sleep(1)
            except Exception as e:
                logger.error(f"❌ API error on attempt {attempt + 1}: {type(e).__name__}: {e}")
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    logger.info(f"⏳ Waiting {wait_time} seconds before retry...")
                    await asyncio.sleep(wait_time)
                else:
                    logger.error("❌ Failed after all retries")
                    return {}
        return {}

    def _openai_analyze_batch_sync(self, qa_pairs: List[str], sample_cols: List[str], question_context: Dict[str, str]) -> Dict:
        """Synchronous version of OpenAI batch analysis - avoids event loop conflicts"""
        if not qa_pairs:
            logger.warning("No QA pairs to analyze")
            return {}

        logger.info(f"🔍 Analyzing batch of {len(qa_pairs)} QA pairs with OpenAI API...")

        max_retries = 3
        for attempt in range(max_retries):
            try:
                prompt = self._create_optimized_prompt(qa_pairs, sample_cols, question_context)
                logger.info(f"📤 Sending request to OpenAI API (attempt {attempt + 1}/{max_retries})...")

                response = self.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2,  # Lower temperature for more consistent results
                    top_p=0.95,
                    seed=42,
                    max_tokens=2000,
                    timeout=45
                )

                logger.info(f"✅ Received response from OpenAI API")
                result_text = response.choices[0].message.content.strip()
                logger.debug(f"Raw response (first 200 chars): {result_text[:200]}")

                # Clean JSON extraction
                clean_text = re.sub(r"^```(?:json)?|```$", "", result_text, flags=re.IGNORECASE | re.MULTILINE).strip()
                match = re.search(r"\{.*\}", clean_text, re.DOTALL)
                if match:
                    clean_text = match.group(0)

                try:
                    parsed = json.loads(clean_text)
                    logger.info(f"✅ Successfully parsed JSON response with {len(parsed)} rows")

                    # Add small delay after successful API call to avoid rate limiting
                    time.sleep(1)

                    return parsed
                except json.JSONDecodeError:
                    parsed = json.loads(result_text)
                    logger.info(f"✅ Successfully parsed JSON response (fallback) with {len(parsed)} rows")

                    # Add small delay after successful API call to avoid rate limiting
                    time.sleep(1)

                    return parsed

            except json.JSONDecodeError as je:
                logger.warning(f"⚠️ JSON parse error on attempt {attempt + 1}: {je}")
                logger.warning(f"Response text: {result_text[:500]}")
                if attempt == max_retries - 1:
                    logger.error("❌ Failed to parse JSON after all retries")
                    return {}
                # Wait before retry
                time.sleep(1)
            except Exception as e:
                logger.error(f"❌ API error on attempt {attempt + 1}: {type(e).__name__}: {e}")
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    logger.info(f"⏳ Waiting {wait_time} seconds before retry...")
                    time.sleep(wait_time)
                else:
                    logger.error("❌ Failed after all retries")
                    return {}
        return {}

    def _process_batch_sync(self, batch_data: Tuple[pd.DataFrame, List[int]]) -> List[QAResult]:
        """Process batch with enhanced detection logic"""
        batch_df, row_indices = batch_data
        normalized_df_cols = {normalize_colname(col): col for col in batch_df.columns}
        normalized_qmap = {normalize_colname(k): k for k in self.question_map.keys()}
        existing_cols = [normalized_df_cols[ncol] for ncol in normalized_qmap.keys() if ncol in normalized_df_cols]

        # Store mapped columns count for percentage calculation
        self._mapped_columns_count = len(existing_cols)

        if not existing_cols:
            return [QAResult("No matching columns", False, [])] * len(batch_df)

        question_context = {}
        for col in existing_cols:
            normalized_col = normalize_colname(col)
            for qid, qtext in self.question_map.items():
                if normalize_colname(qid) == normalized_col:
                    question_context[col] = qtext
                    break

        # STEP 1: Collect all answers and detect which need translation
        all_answers = []
        answer_metadata = []  # Store (row_idx, col, answer, question_text)

        for idx, (_, row) in enumerate(batch_df.iterrows()):
            for col in existing_cols:
                if pd.notna(row[col]) and str(row[col]).strip():
                    answer = str(row[col]).strip()

                    # Skip very short answers but allow single meaningful words
                    if len(answer) < 2:
                        continue

                    question_text = question_context.get(col, "")
                    all_answers.append(answer)
                    answer_metadata.append((idx, col, answer, question_text))

        # STEP 2: Batch translate all non-English answers at once
        logger.info(f"🌐 Checking {len(all_answers)} answers for translation needs...")
        translations = self._translate_batch_sync(all_answers)
        logger.info(f"✅ Translation complete for batch")

        # STEP 3: Build QA pairs and row data using translated answers
        qa_pairs = []
        row_data = [[] for _ in range(len(batch_df))]

        for idx, col, original_answer, question_text in answer_metadata:
            # Get translated version (or original if no translation needed)
            answer_for_analysis = translations.get(original_answer, original_answer)

            # Double-check that we have actual content after translation
            if not answer_for_analysis or len(answer_for_analysis.strip()) < 1:
                logger.warning(f"Row{row_indices[idx]} {col}: Translation resulted in empty text, using original")
                answer_for_analysis = original_answer

            # Ensure answer is visible in the prompt - truncate but keep meaningful content
            answer_preview = answer_for_analysis[:300] if len(answer_for_analysis) > 300 else answer_for_analysis
            qa_pairs.append(f"Row{row_indices[idx]} | {col} | Q: {question_text[:100]} | A: {answer_preview}")
            row_data[idx].append((col, original_answer, answer_for_analysis, question_text))

        # Call OpenAI API - use synchronous approach to avoid event loop conflicts
        try:
            ai_result = self._openai_analyze_batch_sync(qa_pairs, existing_cols, question_context)
        except Exception as e:
            logger.error(f"Error in OpenAI analysis: {e}")
            ai_result = {}

        # Process results
        results = []
        for idx, row_qa_data in enumerate(row_data):
            issues = []
            has_flag = False
            flagged_columns = []  # Track which columns are flagged

            # Check for identical answers across columns
            answer_to_columns = {}
            for col, original_answer, translated_answer, question_text in row_qa_data:
                answer_lower = translated_answer.strip().lower()
                if answer_lower in answer_to_columns:
                    answer_to_columns[answer_lower].append(col)
                else:
                    answer_to_columns[answer_lower] = [col]

            for answer_text, cols in answer_to_columns.items():
                if len(cols) > 1:
                    issues.append(f"Identical answer '{answer_text[:50]}...' in {len(cols)} columns")
                    has_flag = True
                    flagged_columns.extend(cols)  # Flag all columns with identical answers

            # Fast quality checks (gibberish, profanity, etc.) - use translated version
            for col, original_answer, translated_answer, question_text in row_qa_data:
                quality_issues = self._fast_quality_check(translated_answer, check_language=False)
                if quality_issues:
                    issues.extend([f"{col}: {issue}" for issue in quality_issues])
                    has_flag = True
                    if col not in flagged_columns:
                        flagged_columns.append(col)

            # Check fraud detection - row_indices[idx] is 1-based row number
            # Convert to 0-based position for comparison with self._fraud_rows
            current_row_position = row_indices[idx] - 1

            if current_row_position in self._fraud_rows:
                # Find which Record IDs this one matches
                # Get the current record ID
                current_record_id = self._position_to_record_id.get(current_row_position, current_row_position + 1)

                # Get the fraud group this position belongs to
                if current_row_position in self._position_to_fraud_group:
                    # Get all Record IDs in this fraud group except the current one
                    all_group_record_ids = self._position_to_fraud_group[current_row_position]
                    fraud_match_record_ids = [rid for rid in all_group_record_ids if rid != current_record_id]
                else:
                    # Fallback: shouldn't happen, but just in case
                    fraud_match_record_ids = []

                # Log the actual answers for debugging
                if self._df is not None:
                    current_answers = []
                    for col in existing_cols:
                        if pd.notna(self._df.iloc[current_row_position][col]):
                            current_answers.append(f"{col}={str(self._df.iloc[current_row_position][col])[:20]}")
                    logger.info(f"Fraud flagged for Record ID {current_record_id}: {' | '.join(current_answers[:3])}")

                issues.append(f"Fraud Detection (duplicate/similar to Record IDs: {fraud_match_record_ids[:5]})")
                has_flag = True
                # Fraud detection flags the entire row, not specific columns

            # Process AI analysis results
            row_key = f"Row{row_indices[idx]}"
            if row_key in ai_result:
                for col, detail in ai_result[row_key].items():
                    if isinstance(detail, dict):
                        category = detail.get("category", "")
                        reason = detail.get("reason", "")[:80]

                        # FILTER OUT FALSE "no answer" FLAGS
                        # If we have data in row_qa_data for this column, it means there IS an answer
                        has_answer_for_col = any(c == col for c, _, _, _ in row_qa_data)
                        is_false_empty_flag = has_answer_for_col and ("no answer" in reason.lower() or "provides no" in reason.lower() or "empty" in reason.lower())

                        if is_false_empty_flag:
                            logger.warning(f"Row{row_indices[idx]} {col}: AI incorrectly flagged as 'no answer' - IGNORED")
                            continue  # Skip this false flag

                        # Flag Nonsensical, Gibberish, and Profanity
                        if category in ["Nonsensical", "Gibberish", "Profanity"]:
                            issues.append(f"{col}: {category} - {reason}")
                            has_flag = True
                            if col not in flagged_columns:
                                flagged_columns.append(col)

                        # ONLY flag AI-produced if EXTREMELY strong indicators present
                        # Do NOT flag if answer makes sense, has spelling errors, or sounds remotely human
                        elif category == "AI-produced":
                            reason_lower = reason.lower()

                            # Check for VERY STRONG AI indicators (need multiple)
                            ai_cliches = [
                                "delve", "multifaceted", "paradigm", "leverage",
                                "robust", "holistic", "synergy", "ecosystem"
                            ]
                            robotic_phrases = [
                                "it's worth noting", "it is important to note",
                                "in conclusion", "to summarize", "various factors",
                                "comprehensive approach", "wide range of", "plethora of"
                            ]

                            # Count how many AI indicators are present
                            ai_score = 0
                            for cliche in ai_cliches:
                                if cliche in reason_lower:
                                    ai_score += 1
                            for phrase in robotic_phrases:
                                if phrase in reason_lower:
                                    ai_score += 1

                            # Check if reason mentions spelling errors (disqualifies AI)
                            has_spelling_error = "spelling" in reason_lower or "misspell" in reason_lower

                            # Check if reason says it makes sense
                            makes_sense = "makes sense" in reason_lower or "coherent" in reason_lower

                            # ONLY flag if: high AI score AND no spelling errors AND doesn't make sense
                            # Require at least 2 strong AI indicators
                            if ai_score >= 2 and not has_spelling_error and not makes_sense:
                                # Additional check - reason must mention "template" or "robotic" or "corporate"
                                strong_indicators = ["template", "robotic", "corporate", "boilerplate", "generic template"]
                                if any(indicator in reason_lower for indicator in strong_indicators):
                                    issues.append(f"{col}: {category} - {reason}")
                                    has_flag = True
                                    if col not in flagged_columns:
                                        flagged_columns.append(col)
                            # Otherwise, do NOT flag it

            reason_text = " | ".join(issues) if issues else "No issues detected"
            results.append(QAResult(reason_text, has_flag, flagged_columns))

        return results

    def analyze_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Main analysis function with STRICT fraud detection rules"""
        if df.empty:
            logger.error("Empty dataframe provided")
            return df

        # Store reference to dataframe for fraud detection
        self._df = df

        logger.info(f"Starting analysis of {len(df)} rows with {len(df.columns)} columns")
        logger.info(f"Question map has {len(self.question_map)} questions")

        # Debug: Show first few column names
        logger.info(f"DataFrame columns (first 10): {list(df.columns[:10])}")
        logger.info(f"Question map keys (first 10): {list(self.question_map.keys())[:10]}")

        # Match columns with question map
        normalized_df_cols = {normalize_colname(col): col for col in df.columns}
        normalized_qmap = {normalize_colname(k): k for k in self.question_map.keys()}
        existing_cols = [normalized_df_cols[ncol] for ncol in normalized_qmap.keys() if ncol in normalized_df_cols]

        logger.info(f"Normalized DF columns (first 10): {list(normalized_df_cols.keys())[:10]}")
        logger.info(f"Normalized question map keys (first 10): {list(normalized_qmap.keys())[:10]}")
        logger.info(f"Matching columns found: {len(existing_cols)}")

        if not existing_cols:
            logger.warning("❌ No matching columns found between DataFrame and question map!")
            logger.warning(f"DataFrame has {len(df.columns)} columns, question map has {len(self.question_map)} questions")
            logger.warning("This means OpenAI analysis will be SKIPPED!")
            df["QA Reason"] = "No matching columns"
            df["QA Flag"] = False
            return df

        self._existing_cols = existing_cols
        logger.info(f"✅ Processing {len(existing_cols)} matching columns with OpenAI analysis")

        # ===== STRICT FRAUD DETECTION RULES =====
        # 1. IGNORE completely blank/empty rows - DO NOT FLAG THEM
        # 2. IGNORE rows with very few answers (< 3 non-empty answers)
        # 3. FLAG rows that have IDENTICAL answer patterns (when they have sufficient content)
        # 4. ALL answers must match exactly - even one different answer means NOT fraud

        row_signatures = {}
        fraud_groups = {}  # Track which rows are duplicates of which

        # Store actual row data for comparison
        row_data_store = {}

        # Minimum number of non-empty answers required for fraud detection
        MIN_ANSWERS_FOR_FRAUD_CHECK = 3  # Adjust this threshold as needed

        # Check if 'Record ID' column exists
        has_record_id = 'Record ID' in df.columns

        for idx, row in df.iterrows():
            # Build ordered signature: maintain column order and values
            row_signature_parts = []
            non_empty_count = 0  # Count actual non-empty answers
            row_display = []  # For debugging
            
            for col in existing_cols:
                if pd.notna(row[col]) and str(row[col]).strip():
                    # Get original answer (preserve case for display)
                    original_answer = str(row[col]).strip()
                    # Normalize for comparison: lowercase, remove extra spaces
                    answer_normalized = original_answer.lower()
                    answer_normalized = re.sub(r'\s+', ' ', answer_normalized)
                    
                    row_signature_parts.append(answer_normalized)
                    row_display.append(f"{col}={original_answer}")
                    non_empty_count += 1  # Count this as content
                else:
                    row_signature_parts.append("__EMPTY__")
                    row_display.append(f"{col}=EMPTY")
            
            # CRITICAL RULE 1: Skip completely blank rows
            if non_empty_count == 0:
                logger.debug(f"Row {idx + 1}: Completely blank - IGNORED from fraud detection")
                continue
            
            # CRITICAL RULE 2: Skip rows with too few answers (mostly empty)
            if non_empty_count < MIN_ANSWERS_FOR_FRAUD_CHECK:
                logger.debug(f"Row {idx + 1}: Only {non_empty_count} answer(s) - IGNORED (threshold: {MIN_ANSWERS_FOR_FRAUD_CHECK})")
                continue
            
            # Create signature - exact sequence of answers
            combined_signature = tuple(row_signature_parts)
            
            # Store row data for debugging
            row_data_store[idx] = {
                'signature': combined_signature,
                'display': ' | '.join(row_display[:5]),
                'row_num': idx + 1,
                'non_empty_count': non_empty_count
            }
            
            # RULE 3: Check if this EXACT row pattern already exists
            if combined_signature in row_signatures:
                original_row_idx = row_signatures[combined_signature]
                
                # Debug: Print both rows being compared
                logger.warning(f"⚠️ DUPLICATE DETECTED:")
                logger.warning(f"  Original Row {original_row_idx + 1}: {row_data_store[original_row_idx]['display']}")
                logger.warning(f"  Duplicate Row {idx + 1}: {row_data_store[idx]['display']}")
                logger.warning(f"  Non-empty answers: {row_data_store[idx]['non_empty_count']}")
                
                # Add both to fraud_groups
                if original_row_idx not in fraud_groups:
                    fraud_groups[original_row_idx] = [original_row_idx]
                fraud_groups[original_row_idx].append(idx)
            else:
                # First occurrence - store it
                row_signatures[combined_signature] = idx
        
        # Flatten fraud groups into fraud_rows set and track Record IDs
        fraud_rows = set()

        # Check if 'Record ID' column exists
        has_record_id = 'Record ID' in df.columns

        for original_row_idx, duplicate_rows in fraud_groups.items():
            fraud_rows.update(duplicate_rows)

            # Get Record IDs for this fraud group
            if has_record_id:
                record_ids = []
                for row_idx in duplicate_rows:
                    if row_idx < len(df):
                        record_id = df.iloc[row_idx]['Record ID'] if pd.notna(df.iloc[row_idx]['Record ID']) else row_idx + 1
                        record_ids.append(record_id)
                        # Store position to Record ID mapping
                        self._position_to_record_id[row_idx] = record_id

                # Store fraud group with Record IDs
                self._fraud_groups_record_ids[original_row_idx] = record_ids

                # Map each position to its fraud group Record IDs
                for row_idx in duplicate_rows:
                    self._position_to_fraud_group[row_idx] = record_ids

                dup_row_nums = [r + 1 for r in duplicate_rows]
                logger.info(f"📍 Fraud group detected: Rows {dup_row_nums} (Record IDs: {record_ids}) are identical")
            else:
                dup_row_nums = [r + 1 for r in duplicate_rows]
                logger.info(f"📍 Fraud group detected: Rows {dup_row_nums} are identical")

        self._fraud_rows = fraud_rows
        logger.info(f"✅ Fraud detection complete: {len(fraud_rows)} fraudulent rows in {len(fraud_groups)} groups")
        logger.info(f"🚫 Empty rows and rows with <{MIN_ANSWERS_FOR_FRAUD_CHECK} answers were IGNORED")
        
        # Extra debug: Show samples of flagged rows
        if fraud_rows and len(fraud_rows) <= 10:
            logger.info("=== Sample of flagged rows ===")
            for row_idx in sorted(list(fraud_rows)[:5]):
                if row_idx in row_data_store:
                    logger.info(f"  Row {row_idx + 1}: {row_data_store[row_idx]['display']}")
        
        logger.info(f"Rules: (1) Blank rows IGNORED (2) Rows with <{MIN_ANSWERS_FOR_FRAUD_CHECK} answers IGNORED (3) Only duplicate rows with sufficient content flagged")

        # Create batches
        batches = []
        for i in range(0, len(df), self.batch_size):
            batch_df = df.iloc[i:i+self.batch_size]
            row_indices = list(range(i+1, min(i+self.batch_size+1, len(df)+1)))
            batches.append((batch_df, row_indices))

        # Process batches with delay between batches for production stability
        all_results = []
        logger.info(f"Processing {len(batches)} batches with {self.batch_size} rows each...")

        # Process batches sequentially with small delays to avoid rate limiting
        for batch_idx, batch_data in enumerate(batches):
            logger.info(f"Processing batch {batch_idx + 1}/{len(batches)}...")
            batch_result = self._process_batch_sync(batch_data)
            all_results.extend(batch_result)

            # Add delay between batches (except after the last batch)
            if batch_idx < len(batches) - 1:
                delay = 1.0  # 1 second delay between batches
                logger.info(f"⏳ Waiting {delay} seconds before next batch...")
                time.sleep(delay)

        # Add results to dataframe
        df["QA Reason"] = [r.reason for r in all_results]
        df["QA Flag"] = [r.flag for r in all_results]

        # Store flagged columns for highlighting (as JSON string)
        df["_Flagged_Columns"] = [",".join(r.flagged_columns) if r.flagged_columns else "" for r in all_results]

        # Calculate QA Flag % - percentage of MAPPED questions that were flagged
        # Total questions = number of questions in question_map
        total_questions = len(self.question_map) if self.question_map else 0

        # Create a normalized mapping for matching
        # question_map keys might be "Q1", "[Q1]", etc.
        # Column names in issues might be "Q1", "[Q1]", etc.
        normalized_qmap_keys = {}
        if self.question_map:
            for qid in self.question_map.keys():
                # Normalize: remove brackets and spaces
                normalized_key = qid.replace("[", "").replace("]", "").strip()
                normalized_qmap_keys[normalized_key] = qid

        qa_flag_percentages = []
        for idx, row in df.iterrows():
            reason = row["QA Reason"]

            # Check for fraud detection (always 100%)
            if pd.notna(reason) and ("Fraud Detection" in reason or "duplicate/similar" in reason):
                qa_flag_percentages.append("100%")
                continue

            # Count unique question IDs flagged in QA Reason
            # QA Reason format: "Q1: issue | Q2: issue | Q3: issue" or "[Q1]: issue | [Q2]: issue"
            flagged_question_ids = set()

            if pd.notna(reason) and reason != "No issues detected" and reason != "-" and reason != "":
                # Split by | to get individual issues
                issues = reason.split("|")
                for issue in issues:
                    issue = issue.strip()
                    # Extract question ID (everything before the first colon)
                    if ":" in issue:
                        qid_raw = issue.split(":")[0].strip()
                        # Normalize the qid from the reason
                        qid_normalized = qid_raw.replace("[", "").replace("]", "").strip()

                        # Check if this normalized qid exists in question_map
                        if qid_normalized in normalized_qmap_keys:
                            flagged_question_ids.add(qid_normalized)

                        # Debug logging for first few rows
                        if idx < 5:
                            logger.debug(f"Row {idx}: Issue='{issue}', QID_raw='{qid_raw}', QID_norm='{qid_normalized}', Found={qid_normalized in normalized_qmap_keys}")

            # Calculate percentage
            flagged_count = len(flagged_question_ids)
            if total_questions > 0 and flagged_count > 0:
                percentage = int((flagged_count / total_questions) * 100)
                qa_flag_percentages.append(f"{percentage}%")
            else:
                qa_flag_percentages.append("0%")

        df["QA Flag %"] = qa_flag_percentages

        logger.info(f"📊 QA Flag % calculation: Total questions in map = {total_questions}")

        # Reorder columns: QA Flag, QA Flag %, QA Reason first, _Flagged_Columns at end (hidden column)
        qa_columns = ['QA Flag', 'QA Flag %', 'QA Reason']
        other_columns = [col for col in df.columns if col not in qa_columns + ['_Flagged_Columns']]
        df = df[qa_columns + other_columns + ['_Flagged_Columns']]

        flag_count = sum(1 for r in all_results if r.flag)
        logger.info(f"Analysis complete: {flag_count}/{len(df)} rows flagged ({flag_count/len(df)*100:.1f}%)")
        return df


def optimize_dataframe_loading(file_path: str) -> Optional[pd.DataFrame]:
    """Load and optimize dataframe - normalizes column names to remove extra spaces"""
    try:
        df = pd.read_excel(file_path, engine="openpyxl")

        # Normalize column names to remove extra spaces
        # This ensures columns like "SC3r4oe " (with trailing space) match "SC3r4oe" in Datamap
        df.columns = [col.strip() for col in df.columns]

        for col in df.select_dtypes(include=["object"]).columns:
            if df[col].nunique() / len(df) < 0.5:
                df[col] = df[col].astype("category")
        logger.info(f"Loaded {len(df)} rows, {len(df.columns)} columns")
        return df
    except Exception as e:
        logger.error(f"Error loading file: {e}")
        return None


def run_ai_written_detection(q_map: Dict[str, str], input_file: str, api_key: Optional[str] = None):
    """
    AI-WRITTEN DETECTION – EXTENDED FILE PROCESSING
    Runs after main() and uses q_map for answer column detection
    Adds a 'Row_Level' sheet to the output Excel file with AI detection results

    Args:
        q_map: Question mapping dictionary
        input_file: Path to input file (same as main's output_file)
        api_key: Optional OpenAI API key. If not provided, loads from environment variable
    """
    from openai import OpenAI

    # ============================================================
    # CONFIG
    # ============================================================

    # Load OpenAI API key from parameter or environment variable
    OPENAI_API_KEY = api_key or os.getenv('OPENAI_API_KEY')
    if not OPENAI_API_KEY:
        logger.error("OPENAI_API_KEY not found in environment variables or parameters")
        return

    INPUT_FILE = input_file

    # Get all answer columns from q_map
    ANSWER_COLS = [qid.replace("[", "").replace("]", "") for qid in q_map.keys()]

    logger.info(f"AI-Written Detection: Using {len(ANSWER_COLS)} columns from q_map")

    AUTO_FLAG_THRESHOLD = 0.75
    MANUAL_REVIEW_THRESHOLD = 0.50

    client = OpenAI(api_key=OPENAI_API_KEY)

    # ============================================================
    # PROMPT (SELF-CALIBRATING, ROW-COMPARISON)
    # ============================================================

    AI_DETECT_PROMPT = """
You are a STRICT AI-written response detector.

You are given multiple responses to the SAME open-ended question.

STEP 1: Decide what a NORMAL HUMAN response length should be:
- SHORT, MEDIUM, or LONG.

STEP 2: Compare responses AGAINST EACH OTHER.
Determine what looks normal for this group.

STEP 3: Identify responses that stand out due to:
• Unusually fluent, polished, or formal writing
• Clear structured or template-like organization
• Length noticeably greater than most others

STEP 4: Label AI-WRITTEN ONLY IF:
• Expected length = SHORT or MEDIUM
• The response is an OUTLIER within the group
• Strong AI-writing indicators are present

Be conservative. Do NOT guess.

OUTPUT FORMAT (JSON ONLY):
{
  "expected_length": "SHORT | MEDIUM | LONG",
  "results": [
    {
      "row_id": <int>,
      "ai_written": true | false,
      "confidence": 0.00 to 1.00,
      "reason": "explanation relative to other responses"
    }
  ]
}
"""

    # ============================================================
    # LOAD & PREP DATA
    # ============================================================

    logger.info(f"Loading data from {INPUT_FILE}...")
    df_original = pd.read_excel(INPUT_FILE)

    # Find which q_map columns exist in the dataframe
    existing_answer_cols = []
    for col in ANSWER_COLS:
        if col in df_original.columns:
            existing_answer_cols.append(col)
        else:
            # Try normalized matching
            for df_col in df_original.columns:
                if normalize_colname(col) == normalize_colname(df_col):
                    existing_answer_cols.append(df_col)
                    break

    if not existing_answer_cols:
        logger.error(f"No q_map columns found in dataframe. Available columns: {list(df_original.columns)[:20]}")
        return

    logger.info(f"Found {len(existing_answer_cols)} matching columns for AI detection")

    # ============================================================
    # HELPER FUNCTIONS
    # ============================================================

    def clean_text_for_embedding(x):
        if pd.isna(x):
            return ""
        return str(x).strip()

    def get_embeddings_safe(texts, batch_size=20):
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = [t for t in texts[i:i + batch_size] if t]
            if not batch:
                continue

            resp = client.embeddings.create(
                model="text-embedding-3-small",
                input=batch
            )

            all_embeddings.extend([e.embedding for e in resp.data])
            time.sleep(0.2)

        return np.array(all_embeddings) if all_embeddings else np.array([])

    def cosine_similarity_matrix(X):
        if len(X) == 0:
            return np.array([])
        X = X / np.linalg.norm(X, axis=1, keepdims=True)
        return np.dot(X, X.T)

    def run_ai_detection_batch(df_batch, answer_col):
        responses = "\n".join(
            f"Row {rid}: {text}"
            for rid, text in zip(df_batch["_row_id"], df_batch[answer_col])
        )

        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": AI_DETECT_PROMPT},
                {"role": "user", "content": responses}
            ],
            temperature=0.0,
            max_tokens=1800
        )

        return json.loads(resp.choices[0].message.content)

    # ============================================================
    # PROCESS EACH COLUMN
    # ============================================================

    all_results = []

    for ANSWER_COL in existing_answer_cols:
        logger.info(f"Processing column: {ANSWER_COL}")

        # Filter rows with valid data for this column
        df = df_original[df_original[ANSWER_COL].notna() & df_original[ANSWER_COL].astype(str).str.strip().ne("")].copy()
        df["_row_id"] = df.index

        if df.shape[0] < 4:
            logger.warning(f"⚠️ Too few responses in {ANSWER_COL} for reliable comparison. Skipping.")
            continue

        logger.info(f"Processing {len(df)} rows for {ANSWER_COL}...")

        try:
            # AI Analysis
            analysis = run_ai_detection_batch(df, ANSWER_COL)

            # Merge AI Results
            results = []
            for r in analysis["results"]:
                results.append({
                    "_row_id": r["row_id"],
                    ANSWER_COL: df.loc[df["_row_id"] == r["row_id"], ANSWER_COL].values[0] if len(df.loc[df["_row_id"] == r["row_id"], ANSWER_COL].values) > 0 else "",
                    "Expected_Length": analysis["expected_length"],
                    "AI_Detected": r["ai_written"],
                    "AI_Confidence_Model": r["confidence"],
                    "AI_Reason": r["reason"]
                })

            df_results = pd.DataFrame(results)

            if len(df_results) == 0:
                continue

            # Semantic Similarity
            texts = [clean_text_for_embedding(df.loc[df["_row_id"] == rid, ANSWER_COL].values[0])
                     for rid in df_results["_row_id"] if len(df.loc[df["_row_id"] == rid, ANSWER_COL].values) > 0]

            if len(texts) >= 2:
                embeddings = get_embeddings_safe(texts)
                if len(embeddings) > 0:
                    sim_matrix = cosine_similarity_matrix(embeddings)
                    df_results["Semantic_Similarity"] = [
                        np.mean([sim_matrix[i][j] for j in range(len(texts)) if i != j])
                        for i in range(len(texts))
                    ]
                else:
                    df_results["Semantic_Similarity"] = 0.0
            else:
                df_results["Semantic_Similarity"] = 0.0

            # Self-Calibrated Confidence
            mean_conf = df_results["AI_Confidence_Model"].mean()
            std_conf = df_results["AI_Confidence_Model"].std() + 1e-6

            calibrated = []
            for _, row in df_results.iterrows():
                z = (row["AI_Confidence_Model"] - mean_conf) / std_conf
                conf = row["AI_Confidence_Model"]

                if z > 1.0:
                    conf = min(conf + 0.15, 1.0)
                elif z < 0:
                    conf = max(conf - 0.15, 0.0)

                calibrated.append(conf)

            df_results["AI_Confidence_Calibrated"] = calibrated

            df_results["AI_Confidence_Final"] = df_results.apply(
                lambda r: min(r["AI_Confidence_Calibrated"] + 0.15, 1.0)
                if r["AI_Detected"] and r["Semantic_Similarity"] > 0.85
                else r["AI_Confidence_Calibrated"],
                axis=1
            )

            # Review Action
            def review_action(row):
                if not row["AI_Detected"]:
                    return "Accept (Human)"
                if row["AI_Confidence_Final"] >= AUTO_FLAG_THRESHOLD:
                    return "Auto-Flag AI"
                if row["AI_Confidence_Final"] >= MANUAL_REVIEW_THRESHOLD:
                    return "Manual Review"
                return "Accept (Human)"

            df_results["Review_Action"] = df_results.apply(review_action, axis=1)

            all_results.append(df_results)
            logger.info(f"✅ Completed AI detection for {ANSWER_COL}")

        except Exception as e:
            logger.error(f"Error processing column {ANSWER_COL}: {e}")
            continue

    # ============================================================
    # EXPORT
    # ============================================================

    if not all_results:
        logger.warning("No results to export")
        return

    final_df = pd.concat(all_results, ignore_index=True)

    # Get all answer column names (q_map columns that exist in the results)
    standard_cols = ["_row_id", "Expected_Length", "AI_Detected", "AI_Confidence_Model",
                     "AI_Confidence_Calibrated", "AI_Confidence_Final", "Semantic_Similarity",
                     "Review_Action", "AI_Reason"]
    answer_cols_in_df = [col for col in final_df.columns if col not in standard_cols]

    # Build export columns - include all answer columns + standard output columns
    export_cols = answer_cols_in_df + ["Expected_Length", "AI_Detected",
                   "AI_Confidence_Final", "Semantic_Similarity", "Review_Action", "AI_Reason"]
    final_df = final_df[export_cols]

    try:
        logger.info(f"📝 Writing Row_Level sheet with {len(final_df)} rows and {len(final_df.columns)} columns")

        # Add Row_Level sheet to existing file without changing original data
        with pd.ExcelWriter(INPUT_FILE, engine='openpyxl', mode='a', if_sheet_exists='replace') as writer:
            final_df.to_excel(writer, sheet_name="Row_Level", index=False)

        logger.info(f"✅ AI detection completed for {len(existing_answer_cols)} columns")
        logger.info(f"📁 Added 'Row_Level' sheet to {INPUT_FILE}")

        # Verify the sheet was actually written
        import openpyxl
        wb = openpyxl.load_workbook(INPUT_FILE)
        if "Row_Level" in wb.sheetnames:
            logger.info(f"✅ VERIFIED: Row_Level sheet exists in file with {wb['Row_Level'].max_row} rows")
        else:
            logger.error(f"❌ FAILED: Row_Level sheet NOT found in file! Sheets: {wb.sheetnames}")
        wb.close()

    except Exception as e:
        logger.error(f"❌ Error saving AI detection results: {e}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
