import React, { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import axios from 'axios';

const API_BASE = (process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const LANGUAGE_CODES = {
  English: 'en',
  Hindi: 'hi',
  Marathi: 'mr',
  Telugu: 'te',
  Tamil: 'ta',
  Kannada: 'kn',
};

const TextResultBox = ({ apiResponse, selectedLanguage }) => {
  const [text, setText] = useState('No response text available');
  const [translatedText, setTranslatedText] = useState('');
  const [isTranslating, setIsTranslating] = useState(false);
  const [translationError, setTranslationError] = useState('');

  useEffect(() => {
    const responseText = apiResponse?.candidates?.[0]?.content?.parts
      ?.map((part) => part?.text || '')
      .join('\n\n');
    setText(responseText?.trim() || 'Response text is empty');
  }, [apiResponse]);

  useEffect(() => {
    let cancelled = false;
    const target = LANGUAGE_CODES[selectedLanguage];

    const translate = async () => {
      setTranslatedText('');
      setTranslationError('');
      if (!target || target === 'en' || !text || text === 'No response text available') {
        setIsTranslating(false);
        return;
      }

      setIsTranslating(true);
      try {
        const response = await axios.post(
          `${API_BASE}/api/translate`,
          { text, source: 'en', target },
          { timeout: 60000 }
        );
        if (!cancelled) setTranslatedText(response.data.translatedText || '');
      } catch (error) {
        if (!cancelled) {
          const detail = error.response?.data?.detail;
          setTranslationError(
            typeof detail === 'string'
              ? detail
              : 'Translation is temporarily unavailable. The original English answer is still shown.'
          );
        }
      } finally {
        if (!cancelled) setIsTranslating(false);
      }
    };

    translate();
    return () => { cancelled = true; };
  }, [selectedLanguage, text]);

  const displayText = translatedText || text;

  return (
    <div className="text-justify p-6 max-w-4xl mx-auto bg-white border border-gray-200 rounded-lg shadow-md">
      {isTranslating && (
        <div className="mb-4 text-blue-500" role="status">
          Translating to {selectedLanguage}...
        </div>
      )}
      {translationError && (
        <div className="mb-4 text-amber-700" role="status">{translationError}</div>
      )}
      <div className="prose prose-sm max-w-none">
        <ReactMarkdown>{displayText}</ReactMarkdown>
      </div>
      {apiResponse?.error && (
        <div className="text-red-500 mt-4">Error: {apiResponse.error}</div>
      )}
    </div>
  );
};

export default TextResultBox;
