from dataclasses import dataclass
from typing import Dict, List
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.models.job import JobSource


@dataclass(frozen=True)
class SourceDefinition:
    name: str
    display_name: str
    category: str  # general_portal | internship_fresher | tech_startup | government_portal | company_career
    base_url: str
    source_type: str  # api | career_board | portal | government
    search_method: str  # api_adapter | direct_search_link
    api_available: bool
    reliability_level: str  # official | high | medium
    direct_search_url_template: str = ""
    is_auto_apply_permitted: bool = False

    def build_search_url(self, query: str = "") -> str:
        q = quote_plus((query or "Data Engineering Intern India").strip())
        if self.direct_search_url_template:
            return self.direct_search_url_template.replace("{q}", q)
        return self.base_url


JOB_SOURCE_REGISTRY: List[SourceDefinition] = [
    # Automated Public API & Official Career Board Adapters
    SourceDefinition(
        name="google_careers_india",
        display_name="Google Careers (Official India Search)",
        category="company_career",
        base_url="https://www.google.com/about/careers/applications/jobs/results/?location=India",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="official",
    ),
    SourceDefinition(
        name="amazon_jobs_india",
        display_name="Amazon Jobs (Official India Search)",
        category="company_career",
        base_url="https://www.amazon.jobs/en/search?country=IND",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="official",
    ),
    SourceDefinition(
        name="greenhouse_india",
        display_name="Official Company Boards (Greenhouse India: Zscaler, Okta, Rubrik, Elastic, Databricks, Stripe, MongoDB, Coinbase, Groww, Airbnb, Figma, GitLab, Datadog, Twilio, Scale AI)",
        category="company_career",
        base_url="https://boards-api.greenhouse.io/v1/boards",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="official",
    ),
    SourceDefinition(
        name="lever_india",
        display_name="Official Company Boards (Lever India: Meesho, Paytm, CRED, Spotify, Zeta)",
        category="company_career",
        base_url="https://api.lever.co/v0/postings",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="official",
    ),
    SourceDefinition(
        name="smartrecruiters_india",
        display_name="Official Company Boards (SmartRecruiters India: Bosch)",
        category="company_career",
        base_url="https://api.smartrecruiters.com/v1/companies",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="official",
    ),
    SourceDefinition(
        name="serpapi_google_jobs",
        display_name="Google Jobs via SerpApi (Requires SERPAPI_API_KEY)",
        category="general_portal",
        base_url="https://serpapi.com/search.json",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="high",
    ),
    SourceDefinition(
        name="apify_india_jobs",
        display_name="Apify India Jobs Feed (Naukri, Internshala, Foundit, Shine, Instahyre, Cutshort, Unstop)",
        category="internship_fresher",
        base_url="https://api.apify.com/v2/acts",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="high",
    ),
    SourceDefinition(
        name="jooble_india_api",
        display_name="Jooble India API (Requires JOOBLE_API_KEY)",
        category="general_portal",
        base_url="https://jooble.org/api",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="high",
    ),
    SourceDefinition(
        name="adzuna_india",
        display_name="Adzuna India API (Requires ADZUNA_APP_ID/KEY)",
        category="general_portal",
        base_url="https://api.adzuna.com/v1/api/jobs/in/search/1",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="high",
    ),
    SourceDefinition(
        name="jsearch_india",
        display_name="JSearch India (LinkedIn/Indeed/Glassdoor via RapidAPI)",
        category="general_portal",
        base_url="https://jsearch.p.rapidapi.com/search",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="high",
    ),
    SourceDefinition(
        name="remotive",
        display_name="Remotive Public API (India Verified)",
        category="tech_startup",
        base_url="https://remotive.com/api/remote-jobs",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="high",
    ),
    SourceDefinition(
        name="arbeitnow",
        display_name="Arbeitnow Public API (India Verified)",
        category="general_portal",
        base_url="https://www.arbeitnow.com/api/job-board-api",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="medium",
    ),
    SourceDefinition(
        name="jobicy_india",
        display_name="Jobicy Remote India API",
        category="tech_startup",
        base_url="https://jobicy.com/api/v2/remote-jobs",
        source_type="api",
        search_method="api_adapter",
        api_available=True,
        reliability_level="medium",
    ),

    # General Job Portals (Direct Search Links — respects ToS & anti-bot controls)
    SourceDefinition("linkedin_jobs", "LinkedIn Jobs (India)", "general_portal", "https://www.linkedin.com/jobs/", "portal", "direct_search_link", False, "high", "https://www.linkedin.com/jobs/search/?keywords={q}&location=India"),
    SourceDefinition("naukri", "Naukri", "general_portal", "https://www.naukri.com/", "portal", "direct_search_link", False, "high", "https://www.naukri.com/{q}-jobs-in-india"),
    SourceDefinition("indeed_india", "Indeed India", "general_portal", "https://in.indeed.com/", "portal", "direct_search_link", False, "high", "https://in.indeed.com/jobs?q={q}&l=India"),
    SourceDefinition("foundit", "Foundit", "general_portal", "https://www.foundit.in/", "portal", "direct_search_link", False, "high", "https://www.foundit.in/srp/results?query={q}&locations=India"),
    SourceDefinition("timesjobs", "TimesJobs", "general_portal", "https://www.timesjobs.com/", "portal", "direct_search_link", False, "medium", "https://www.timesjobs.com/candidate/job-search.html?searchType=personalizedSearch&txtKeywords={q}&txtLocation=India"),
    SourceDefinition("shine", "Shine", "general_portal", "https://www.shine.com/", "portal", "direct_search_link", False, "medium", "https://www.shine.com/job-search/{q}-jobs-in-india"),
    SourceDefinition("glassdoor", "Glassdoor India", "general_portal", "https://www.glassdoor.co.in/Job/index.htm", "portal", "direct_search_link", False, "high", "https://www.glassdoor.co.in/Job/india-{q}-jobs-SRCH_IL.0,5_IN115.htm"),
    SourceDefinition("apna", "Apna", "general_portal", "https://apna.co/", "portal", "direct_search_link", False, "medium", "https://apna.co/jobs?search={q}"),
    SourceDefinition("workindia", "WorkIndia", "general_portal", "https://www.workindia.in/", "portal", "direct_search_link", False, "medium", "https://www.workindia.in/jobs-in-india/"),
    SourceDefinition("placementindia", "PlacementIndia", "general_portal", "https://www.placementindia.com/", "portal", "direct_search_link", False, "medium", "https://www.placementindia.com/job-search/search.php?k={q}&l=India"),
    SourceDefinition("jooble", "Jooble India", "general_portal", "https://in.jooble.org/", "portal", "direct_search_link", False, "medium", "https://in.jooble.org/SearchResult?ukw={q}&rgns=India"),
    SourceDefinition("jobsora", "Jobsora India", "general_portal", "https://in.jobsora.com/", "portal", "direct_search_link", False, "medium", "https://in.jobsora.com/jobs-{q}"),

    # Internship & Fresher Platforms
    SourceDefinition("internshala", "Internshala", "internship_fresher", "https://internshala.com/", "portal", "direct_search_link", False, "high", "https://internshala.com/internships/keywords-{q}/"),
    SourceDefinition("naukri_campus", "Naukri Campus", "internship_fresher", "https://www.naukri.com/campus/", "portal", "direct_search_link", False, "high", "https://www.naukri.com/campus/jobs?k={q}"),
    SourceDefinition("freshersworld", "Freshersworld", "internship_fresher", "https://www.freshersworld.com/", "portal", "direct_search_link", False, "medium", "https://www.freshersworld.com/jobs/jobsearch/{q}-jobs-for-freshers"),
    SourceDefinition("freshersnow", "FreshersNow", "internship_fresher", "https://www.freshersnow.com/", "portal", "direct_search_link", False, "medium", "https://www.freshersnow.com/?s={q}"),
    SourceDefinition("letsintern", "LetsIntern", "internship_fresher", "https://www.letsintern.com/", "portal", "direct_search_link", False, "medium", "https://www.letsintern.com/internships"),
    SourceDefinition("youth4work", "Youth4work", "internship_fresher", "https://www.youth4work.com/", "portal", "direct_search_link", False, "medium", "https://www.youth4work.com/Jobs"),
    SourceDefinition("zuno", "Zuno by Foundit", "internship_fresher", "https://www.foundit.in/zuno/", "portal", "direct_search_link", False, "high", "https://www.foundit.in/zuno/internships"),

    # Technology & Startup Platforms
    SourceDefinition("wellfound", "Wellfound (AngelList)", "tech_startup", "https://wellfound.com/", "portal", "direct_search_link", False, "high", "https://wellfound.com/role/l/software-engineer/india"),
    SourceDefinition("cutshort", "Cutshort", "tech_startup", "https://cutshort.io/", "portal", "direct_search_link", False, "high", "https://cutshort.io/jobs?q={q}&location=India"),
    SourceDefinition("instahyre", "Instahyre", "tech_startup", "https://www.instahyre.com/", "portal", "direct_search_link", False, "high", "https://www.instahyre.com/search-jobs/"),
    SourceDefinition("hirist", "Hirist", "tech_startup", "https://www.hirist.tech/", "portal", "direct_search_link", False, "high", "https://www.hirist.tech/search/{q}.html"),
    SourceDefinition("hasjob", "Hasjob (HasGeek)", "tech_startup", "https://hasjob.co/", "portal", "direct_search_link", False, "high", "https://hasjob.co/?q={q}"),
    SourceDefinition("hackerearth", "HackerEarth Jobs", "tech_startup", "https://www.hackerearth.com/jobs/", "portal", "direct_search_link", False, "high", "https://www.hackerearth.com/jobs/"),
    SourceDefinition("unstop", "Unstop", "tech_startup", "https://unstop.com/", "portal", "direct_search_link", False, "high", "https://unstop.com/internships?search={q}"),
    SourceDefinition("hirect", "Hirect", "tech_startup", "https://www.hirect.in/", "portal", "direct_search_link", False, "medium", "https://www.hirect.in/"),

    # Government & Official Internship Portals
    SourceDefinition("aicte_internship", "AICTE Internship Portal", "government_portal", "https://internship.aicte-india.org/", "government", "direct_search_link", False, "official", "https://internship.aicte-india.org/"),
    SourceDefinition("ncs", "National Career Service (NCS)", "government_portal", "https://www.ncs.gov.in/", "government", "direct_search_link", False, "official", "https://www.ncs.gov.in/Pages/Search.aspx"),
    SourceDefinition("pm_internship", "PM Internship Scheme", "government_portal", "https://pminternship.mca.gov.in/", "government", "direct_search_link", False, "official", "https://pminternship.mca.gov.in/"),
    SourceDefinition("niti_aayog", "NITI Aayog Internship", "government_portal", "https://workforindia.niti.gov.in/intern/InternshipEntry/homepage.aspx", "government", "direct_search_link", False, "official"),
    SourceDefinition("meity_digital_india", "MeitY / Digital India", "government_portal", "https://www.meity.gov.in/", "government", "direct_search_link", False, "official", "https://www.meity.gov.in/"),
    SourceDefinition("tulip", "TULIP Internship (MoHUA)", "government_portal", "https://internship.aicte-india.org/tulip.php", "government", "direct_search_link", False, "official"),
    SourceDefinition("dgft", "DGFT Internship", "government_portal", "https://www.dgft.gov.in/", "government", "direct_search_link", False, "official"),

    # Official Company Career Pages (India)
    SourceDefinition("microsoft_india", "Microsoft Careers (India)", "company_career", "https://jobs.careers.microsoft.com/global/en/search?lc=India", "career_board", "direct_search_link", False, "official", "https://jobs.careers.microsoft.com/global/en/search?q={q}&lc=India"),
    SourceDefinition("tcs", "TCS Careers", "company_career", "https://www.tcs.com/careers", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("infosys", "Infosys Careers", "company_career", "https://www.infosys.com/careers/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("wipro", "Wipro Careers", "company_career", "https://careers.wipro.com/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("accenture_india", "Accenture India Careers", "company_career", "https://www.accenture.com/in-en/careers", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("deloitte_india", "Deloitte India Careers", "company_career", "https://www2.deloitte.com/in/en/careers/students.html", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("ibm_india", "IBM Careers (India)", "company_career", "https://www.ibm.com/in-en/careers", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("oracle_india", "Oracle Careers (India)", "company_career", "https://www.oracle.com/in/corporate/careers/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("cisco_india", "Cisco Careers (India)", "company_career", "https://jobs.cisco.com/jobs/SearchJobs/?21178=%5B207928%5D", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("nvidia_india", "NVIDIA Careers (India)", "company_career", "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite?locationCountry=c4f78be1a8f14da0ab49ce1162348a5e", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("adobe_india", "Adobe Careers (India)", "company_career", "https://careers.adobe.com/us/en/search-results?keywords={q}&location=India", "career_board", "direct_search_link", False, "official", "https://careers.adobe.com/us/en/search-results?keywords={q}&location=India"),
    SourceDefinition("salesforce_india", "Salesforce Careers (India)", "company_career", "https://careers.salesforce.com/en/jobs/?country=India", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("jpmorgan_india", "JPMorgan Chase (India)", "company_career", "https://careers.jpmorgan.com/in/en/students/programs", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("flipkart", "Flipkart Careers", "company_career", "https://www.flipkartcareers.com/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("razorpay", "Razorpay Careers", "company_career", "https://razorpay.com/jobs/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("swiggy", "Swiggy Careers", "company_career", "https://careers.swiggy.com/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("zomato", "Zomato Careers", "company_career", "https://www.zomato.com/careers", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("zoho", "Zoho Careers", "company_career", "https://www.zoho.com/careers/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("hcltech", "HCLTech Careers (India)", "company_career", "https://www.hcltech.com/careers/careers-in-india", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("tech_mahindra", "Tech Mahindra Careers", "company_career", "https://careers.techmahindra.com/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("cognizant_india", "Cognizant Careers (India)", "company_career", "https://careers.cognizant.com/india-en/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("freshworks", "Freshworks Careers", "company_career", "https://www.freshworks.com/company/careers/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("qualcomm_india", "Qualcomm India Careers", "company_career", "https://careers.qualcomm.com/careers?location=India", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("sap_india", "SAP India Careers", "company_career", "https://jobs.sap.com/go/Jobs-in-India/869601/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("capgemini_india", "Capgemini India Careers", "company_career", "https://www.capgemini.com/in-en/careers/", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("ey_india", "EY India Careers", "company_career", "https://www.ey.com/en_in/careers", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("kpmg_india", "KPMG India Careers", "company_career", "https://kpmg.com/in/en/home/careers.html", "career_board", "direct_search_link", False, "official"),
    SourceDefinition("pwc_india", "PwC India Careers", "company_career", "https://www.pwc.in/careers.html", "career_board", "direct_search_link", False, "official"),
]

REGISTRY_MAP: Dict[str, SourceDefinition] = {s.name: s for s in JOB_SOURCE_REGISTRY}


def sync_registry_to_db(db: Session) -> List[JobSource]:
    """Ensure all registered job sources exist in the job_sources table without overwriting user active toggles."""
    existing_map = {s.name: s for s in db.query(JobSource).all()}
    for src_def in JOB_SOURCE_REGISTRY:
        rec = existing_map.get(src_def.name)
        if not rec:
            rec = JobSource(
                name=src_def.name,
                display_name=src_def.display_name,
                category=src_def.category,
                source_type=src_def.source_type,
                search_method=src_def.search_method,
                base_url=src_def.base_url,
                direct_search_url_template=src_def.direct_search_url_template,
                api_available=src_def.api_available,
                reliability_level=src_def.reliability_level,
                is_active=True,
                is_auto_apply_permitted=src_def.is_auto_apply_permitted,
            )
            db.add(rec)
            existing_map[src_def.name] = rec
        else:
            rec.display_name = src_def.display_name
            rec.category = src_def.category
            rec.source_type = src_def.source_type
            rec.search_method = src_def.search_method
            rec.base_url = src_def.base_url
            rec.direct_search_url_template = src_def.direct_search_url_template
            rec.api_available = src_def.api_available
            rec.reliability_level = src_def.reliability_level
    db.commit()
    return list(existing_map.values())
