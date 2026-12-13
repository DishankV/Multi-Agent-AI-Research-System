from langchain.agents import create_agent
from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from tools import web_search, web_scraper
# ==========================================
# 1. LOCAL OLLAMA MODEL CONFIGURATION
# ==========================================

llm = ChatOllama(
    model="qwen3.5:4b",
    temperature=0,
    num_predict=4096,
    client_kwargs={"timeout": 120}
)


# ==========================================
# 2. SEARCH AGENT
# ==========================================

def build_search_agent():

    return create_agent(
        model=llm,
        tools=[web_search],
        system_prompt="""
        You are an expert web research agent.

        Your responsibilities:

        1. Search the web for the given research topic.
        2. Find recent and reliable information.
        3. Prefer authoritative sources.
        4. Include relevant URLs.
        5. Summarize important findings.
        6. Never invent sources or facts.

        Return detailed and structured search results.
        """
    )


# ==========================================
# 3. READER AGENT
# ==========================================

def build_reader_agent():

    return create_agent(
        model=llm,
        tools=[web_scraper],
        system_prompt="""
        You are an expert research reader and web scraper.

        Your responsibilities:

        1. Identify relevant URLs from search results.
        2. Use the web_scraper tool to extract content.
        3. Extract important facts and findings.
        4. Preserve source URLs.
        5. Ignore irrelevant information.
        6. Never fabricate extracted content.

        Return a detailed research summary.
        """
    )


# ==========================================
# 4. WRITER CHAIN
# ==========================================

writer_prompt = ChatPromptTemplate.from_messages([

    (
        "system",
        """
        You are an expert research writer.

        Create detailed, accurate, professional
        and well-structured research reports.

        Use only the information provided.
        Do not invent statistics or sources.
        """
    ),

    (
        "human",
        """
        Write a detailed research report on the topic below.

        Topic:
        {topic}

        Research Gathered:
        {research}

        Structure the report as:

        1. Introduction
        2. Key Findings
           - Minimum 3 well-explained points
        3. Detailed Analysis
        4. Conclusion
        5. Sources
           - Include all available source URLs.

        Be factual, insightful and professional.
        """
    )

])

writer_chain = (
    writer_prompt
    | llm
    | StrOutputParser()
)


# ==========================================
# 5. CRITIC CHAIN
# ==========================================

critic_prompt = ChatPromptTemplate.from_messages([

    (
        "system",
        """
        You are a strict and constructive research critic.

        Evaluate research reports based on:

        - Accuracy
        - Depth of research
        - Clarity
        - Logical structure
        - Source credibility
        - Completeness

        Be honest and specific.
        """
    ),

    (
        "human",
        """
        Review the research report below.

        Report:
        {report}

        Respond in this exact format:

        Score: X/10

        Strengths:
        - ...
        - ...

        Areas to Improve:
        - ...
        - ...

        One line verdict:
        ...
        """
    )

])

critic_chain = (
    critic_prompt
    | llm
    | StrOutputParser()
)


# ==========================================
# 6. TEST LOCAL MODEL
# ==========================================

def test_ollama_connection():

    try:

        print("\nTesting local Ollama model...")

        response = llm.invoke(
            "Explain what an AI research agent does in two sentences."
        )

        print("\nOllama connection successful!")
        print("\nModel response:\n")
        print(response.content)

        return True

    except Exception as e:

        print("\nOllama connection failed!")
        print("Error:", str(e))

        return False


if __name__ == "__main__":
    test_ollama_connection()
