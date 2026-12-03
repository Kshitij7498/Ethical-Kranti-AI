

import React, { useState, useEffect, useRef } from 'react';

import { useNavigate } from 'react-router-dom';

import { useTheme } from './ThemeContext';

import axios from 'axios';



const Searchbar = () => {

    const [inputValue, setInputValue] = useState('');

    const [isLoading, setIsLoading] = useState(false);

    const [errorMessage, setErrorMessage] = useState('');



    const navigate = useNavigate();

    const textareaRef = useRef(null);

    const { theme } = useTheme();



    const defaultPrompts = [

        "What are the guidelines for awarding damages in high-value commercial cases?",

        "Explain Section 4 of Indian Commercial Court Act 2015",

        "Summarize recent Indian Supreme Court judgments on property rights",

        "What are the procedural timelines for commercial cases under the Commercial Courts Act?"

    ];



    // Automatically adjust textarea height

    useEffect(() => {

        const textarea = textareaRef.current;



        if (textarea) {

            textarea.style.height = 'auto';

            textarea.style.height = `${textarea.scrollHeight}px`;

        }

    }, [inputValue]);



    // Handle input changes

    const handleInputChange = (e) => {

        setInputValue(e.target.value);

        setErrorMessage('');

    };



    // Call our Python API. Provider keys remain on the backend.

    const callGeminiApi = async (query) => {



    const API_BASE = (

      process.env.REACT_APP_API_URL || "http://127.0.0.1:8000"

        ).replace(/\/$/, "");





        try {

            const response = await axios.post(

                `${API_BASE}/api/research`,

                { searchQuery: query },

                { timeout: 125000 }

            );

            return response.data;

        } catch (error) {

            const detail = error.response?.data?.detail;

            const message =

                (typeof detail === 'string' ? detail : detail?.message) ||

                error.response?.data?.error ||

                error.message ||

                'Unable to reach the Python research backend.';

            throw new Error(message);

        }

    };



    // Handle search submission

    const handleSearchSubmit = async (e) => {

        e.preventDefault();



        const query = inputValue.trim();



        if (!query || isLoading) {

            return;

        }



        setIsLoading(true);

        setErrorMessage('');



        try {

            const apiResponse = await callGeminiApi(query);



            // Validate Gemini response

            const generatedText =

                apiResponse?.candidates?.[0]?.content?.parts

                    ?.map(part => part.text || '')

                    .join('')

                    .trim();



            if (!generatedText) {

                throw new Error(

                    'Gemini returned an empty response. Please try another query.'

                );

            }



            // Navigate to search results

            navigate('/search-results', {

                state: {

                    searchQuery: query,

                    apiResponse: apiResponse

                }

            });



        } catch (error) {

            console.error('Search submission failed:', error);



            setErrorMessage(

                error.message ||

                'An unexpected error occurred. Please try again.'

            );



        } finally {

            setIsLoading(false);

        }

    };



    // Submit using Enter; Shift + Enter creates a new line

    const handleKeyDown = (e) => {

        if (e.key === 'Enter' && !e.shiftKey) {

            e.preventDefault();

            handleSearchSubmit(e);

        }

    };



    return (

        <div className="w-full px-4 sm:px-6 relative z-10">



            <form onSubmit={handleSearchSubmit} className="relative">



                <textarea

                    ref={textareaRef}

                    name="input"

                    placeholder="Enter your research query in detail"

                    spellCheck="false"

                    value={inputValue}

                    onChange={handleInputChange}

                    onKeyDown={handleKeyDown}

                    disabled={isLoading}

                    className={`w-full min-h-[48px] pl-4 pr-12 py-3 text-sm placeholder:text-gray-500 border ${

                        theme === 'dark'

                            ? 'border-[#302A2A] bg-[#060202] text-white'

                            : 'border-gray-300 bg-gray-200 text-black'

                    } rounded-lg resize-none ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50`}

                    rows="1"

                    tabIndex="0"

                />



                <button

                    type="submit"

                    aria-label="Send message"

                    disabled={isLoading || !inputValue.trim()}

                    className={`absolute right-2 bottom-3 p-2 rounded-md text-sm font-medium transition-colors disabled:opacity-50 ${

                        theme === 'dark'

                            ? 'text-gray-300'

                            : 'text-[#302A2A]'

                    }`}

                >

                    {isLoading ? (

                        <svg

                            className="animate-spin h-5 w-5"

                            xmlns="http://www.w3.org/2000/svg"

                            fill="none"

                            viewBox="0 0 24 24"

                        >

                            <circle

                                className="opacity-25"

                                cx="12"

                                cy="12"

                                r="10"

                                stroke="currentColor"

                                strokeWidth="4"

                            />

                            <path

                                className="opacity-75"

                                fill="currentColor"

                                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l-2.647-2.647z"

                            />

                        </svg>

                    ) : (

                        <svg

                            xmlns="http://www.w3.org/2000/svg"

                            width="20"

                            height="20"

                            viewBox="0 0 24 24"

                            fill="none"

                            stroke="currentColor"

                            strokeWidth="2"

                            strokeLinecap="round"

                            strokeLinejoin="round"

                        >

                            <path d="m5 12 7-7 7 7" />

                            <path d="M12 19V5" />

                        </svg>

                    )}

                </button>



            </form>



            {errorMessage && (

                <div

                    role="alert"

                    className="mt-3 p-3 rounded-lg bg-red-100 text-red-700 text-sm"

                >

                    {errorMessage}

                </div>

            )}



            <div className="mt-4">



                <p className={`text-sm mb-2 ${

                    theme === 'dark'

                        ? 'text-gray-300'

                        : 'text-gray-600'

                }`}>

                    Note: Please write complete prompts to provide context

                    for the research AI. For example:

                </p>



                <div className="flex flex-wrap gap-2">



                    {defaultPrompts.map((prompt, index) => (

                        <button

                            key={index}

                            type="button"

                            disabled={isLoading}

                            onClick={() => {

                                setInputValue(prompt);

                                setErrorMessage('');

                            }}

                            className={`text-sm px-3 py-1 rounded-full ${

                                theme === 'dark'

                                    ? 'bg-gray-700 text-white hover:bg-gray-600'

                                    : 'bg-gray-200 text-gray-700 hover:bg-gray-300'

                            } transition-colors disabled:opacity-50`}

                        >

                            {prompt}

                        </button>

                    ))}



                </div>

            </div>



        </div>

    );

};



export default Searchbar;
