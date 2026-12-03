
import React, { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import axios from 'axios';

const API_BASE = (
  process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000'
).replace(/\/$/, '');

const LANGUAGE_CODES = {
  English: 'en',
  Hindi: 'hi',
  Marathi: 'mr',
  Telugu: 'te',
  Tamil: 'ta',
  Kannada: 'kn',
};

const FullAnalysis = ({ apiResponse, selectedLanguage = 'English' }) => {
  const [translatedText, setTranslatedText] = useState('');
  const [isTranslating, setIsTranslating] = useState(false);
  const [translationError, setTranslationError] = useState('');

  const responseText = apiResponse?.candidates?.[0]?.content?.parts
    ?.map((part) => part?.text || '')
    .join('\n\n')
    .trim() || '';

  useEffect(() => {
    let cancelled = false;

    const translateAnalysis = async () => {
      const target = LANGUAGE_CODES[selectedLanguage];

      setTranslatedText('');
      setTranslationError('');

      if (!responseText || !target || target === 'en') {
        setIsTranslating(false);
        return;
      }

      setIsTranslating(true);

      try {
        const response = await axios.post(
          `${API_BASE}/api/translate`,
          {
            text: responseText,
            source: 'en',
            target,
          },
          {
            timeout: 150000,
          }
        );

        if (!cancelled) {
          const result = response.data?.translatedText;

          if (typeof result !== 'string' || !result.trim()) {
            throw new Error('Translation provider returned an empty result.');
          }

          setTranslatedText(result);
        }
      } catch (error) {
        if (!cancelled) {
          const detail = error.response?.data?.detail;

          setTranslationError(
            typeof detail === 'string'
              ? detail
              : error.message === 'Translation provider returned an empty result.'
                ? error.message
                : 'Translation is temporarily unavailable. The original English analysis is still shown.'
          );
        }
      } finally {
        if (!cancelled) {
          setIsTranslating(false);
        }
      }
    };

    translateAnalysis();

    return () => {
      cancelled = true;
    };
  }, [responseText, selectedLanguage]);

  const displayText = translatedText || responseText;

  return (
    <section
      className="space-y-4"
      aria-labelledby="detailed-analysis-heading"
    >
      <h2
        id="detailed-analysis-heading"
        className="text-xl font-bold text-[#302A2A]"
      >
        Detailed Analysis
      </h2>

      {isTranslating && (
        <div className="text-blue-600 text-sm" role="status">
          Translating detailed analysis to {selectedLanguage}...
        </div>
      )}

      {translationError && (
        <div className="text-amber-700 text-sm" role="status">
          {translationError}
        </div>
      )}

      <div className="text-gray-700 prose prose-sm max-w-none">
        <ReactMarkdown>
          {displayText || 'No analysis is available for this query yet.'}
        </ReactMarkdown>
      </div>

      <p className="text-xs text-gray-500">
        Analysis is AI-generated and should be checked against the original
        legislation, judgments, and other authoritative legal sources before
        being relied upon.
      </p>
    </section>
  );
};

export default FullAnalysis;
