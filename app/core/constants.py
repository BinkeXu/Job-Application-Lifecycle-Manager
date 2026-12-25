CATEGORIES = [
    "Software Engineer",
    "Data Engineer",
    "Data Scientist",
    "Data Analyst",
    "Analyst - other",
    "Graduate Program",
    "Machine Learning Engineer",
    "DevOps / Infrastructure",
    "Product Manager",
    "UI/UX Designer",
    "Cybersecurity",
    "IT Support",
    "Sales / Marketing",
    "Other"
]

STAGE_ORDER = {
    "Applied": 1,
    "OA": 2,
    "HR Call": 3,
    "Interviewed": 4,
    "Offer": 5,
}

INDUSTRIES = [
    "Tech & Software",
    "Finance & Banking",
    "Government & Public Sector",
    "Consulting & Professional Services",
    "Transport & Aviation",
    "Telecom & Utilities",
    "Healthcare & Biotech",
    "Retail & FMCG",
    "Manufacturing & Engineering",
    "Education & Research",
    "Agriculture & Environment",
    "Other / Uncategorised",
]

# Specific technical/functional tracks come BEFORE broad "Graduate Program"
# so e.g. "2026 Graduate Data Scientist" maps to "Data Scientist", while
# "2026 Fujitsu Graduate Program" maps to "Graduate Program".
ROLE_KEYWORD_RULES = [
    (r"\b(machine learning|ml\s+engineer|ai\s+engineer|ai\s*&|ai\s+application|ai\s+software|ai\s+image|ai\s+remote|ai\s+research|aiml|llm|deep learning|computer vision|nlp)\b", "Machine Learning Engineer"),
    (r"\b(data\s+scien(tist|ce)|decision\s+scien|research\s+scientist|applied\s+scientist)\b", "Data Scientist"),
    (r"\b(data\s+engineer|analytics\s+engineer|etl\s+developer|bi\s+engineer|data\s+platform|database\s+developer|data\s+developer)\b", "Data Engineer"),
    (r"\b(data\s+analyst|bi\s+analyst|business\s+intelligence|reporting\s+analyst|insights?\s+analyst|pricing\s+analyst|analytics\s+analyst|sql\s+analyst)\b", "Data Analyst"),
    (r"\b(cyber\s*security|infosec|information\s+security|security\s+analyst|security\s+engineer|pen\s*test|soc\s+analyst|iam\s+analyst)\b", "Cybersecurity"),
    (r"\b(devops|sre|site\s+reliability|cloud\s+engineer|infrastructure|platform\s+engineer|systems?\s+engineer|network\s+engineer|sysadmin)\b", "DevOps / Infrastructure"),
    (r"\b(product\s+manager|product\s+owner|program\s+manager|project\s+manager|scrum\s+master|delivery\s+lead)\b", "Product Manager"),
    (r"\b(ui\s*/?\s*ux|ux\s+designer|ui\s+designer|product\s+designer|interaction\s+designer|graphic\s+designer)\b", "UI/UX Designer"),
    (r"\b(it\s+support|service\s+desk|help\s*desk|desktop\s+support|technical\s+support|support\s+analyst|support\s+engineer)\b", "IT Support"),
    (r"\b(sales|marketing|account\s+executive|business\s+development|bdr|sdr|growth\s+manager|seo)\b", "Sales / Marketing"),
    (r"\b(software\s+engineer|software\s+dev|full[\s\-]*stack|front[\s\-]*end|back[\s\-]*end|web\s+dev|mobile\s+dev|ios\s+dev|android\s+dev|application\s+dev|automation\s+engineer|qa\s+engineer|test\s+engineer|sdet|\bswe\b|\bsde\b|developer|programmer|engineer)\b", "Software Engineer"),
    (r"\b(business\s+analyst|financial\s+analyst|risk\s+analyst|operations\s+analyst|policy\s+analyst|research\s+analyst|evaluation\s*&\s*research|quantitative\s+analyst|analyst)\b", "Analyst - other"),
    (r"\b(graduate|early\s+careers?|grad\s+program|intern(ship)?|summer\s+intern|cadets?|fellowship)\b", "Graduate Program"),
]

SENIORITY_RULES = [
    (r"\b(intern(ship)?|summer\s+intern|placement|co-op|student)\b", "Intern / Summer"),
    (r"\b(graduate|grad\b|early\s+careers?|new\s+grad|entry[\s\-]*level)\b", "Graduate"),
    (r"\b(junior|associate|jr\.?|trainee)\b", "Junior / Associate"),
    (r"\b(senior|sr\.?|lead|principal|staff|architect|head\s+of|manager|director)\b", "Senior / Lead"),
]

INDUSTRY_KEYWORD_RULES = [
    (r"\b(bank|bnz|asb|anz|westpac|kiwibank|rabobank|barclays|jpmorgan|goldman|visa|mastercard|stripe|xero|fintech|insurance|iag|tower|suncorp|aia|amp\b|wealth|capital|finance|financial|treasury|acc\s+new\s+zealand|superannuation|fund|invest)\b", "Finance & Banking"),
    (r"\b(council|ministry|department\s+of|mbie|ird|inland\s+revenue|treasury|stats\s+nz|mpi\b|police|defence|nzdf|government|govt|public\s+sector|parliament|kainga\s+ora|waka\s+kotahi|customs|corrections|immigration)\b", "Government & Public Sector"),
    (r"\b(deloitte|pwc|kpmg|ey\b|ernst\s*&\s*young|accenture|mckinsey|bcg|bain|grant\s+thornton|bdo\b|consult(ing|ancy)|advisory|capgemini|abley|crescent)\b", "Consulting & Professional Services"),
    (r"\b(air\s+new\s+zealand|airline|aviation|airport|transport|auckland\s+transport|kiwi\s*rail|logistics|freight|shipping|mainfreight|port\s+of|uber|lyft|evnex|automotive|toyota|honda|ford|tesla)\b", "Transport & Aviation"),
    (r"\b(telecom|spark\b|one\s+nz|vodafone|2\s*degree|2degrees|chorus|meridian|mercury|contact\s+energy|genesis\s+energy|vector|powerco|transpower|energy|utilities|watercare)\b", "Telecom & Utilities"),
    (r"\b(health|hospital|pharma|biotech|medical|clinical|clinic|te\s+whatu\s+ora|southern\s+cross|fisher\s*&\s*paykel\s+healthcare|orion\s+health|dental|wellness)\b", "Healthcare & Biotech"),
    (r"\b(retail|supermarket|woolworths|foodstuffs|countdown|pak'?n'?save|briscoes|warehouse\s+group|kmd|bidfood|fmcg|fonterra|consumer|grocery|e-?commerce|shopify|trade\s+me)\b", "Retail & FMCG"),
    (r"\b(manufactur|abb\b|daifuku|edmi|rocket\s+lab|robotics|hardware|industrial|engineering\s+ltd|construction|fletcher|downer|beca|wsp\b|stantec|aecom|tonkin)\b", "Manufacturing & Engineering"),
    (r"\b(university|school|college|education|polytechnic|institute|aut\b|uoa\b|vuw\b|otago|canterbury|massey|waikato|niwa|cri\b|plant\s*&\s*food|gns|landcare|scaffolding|research\s+centre)\b", "Education & Research"),
    (r"\b(agri|livestock|dairy|farm|forestry|horticulture|enviro|sustainability|climate|conservation|doc\b)\b", "Agriculture & Environment"),
    (r"\b(software|tech|saas|ai\b|\.ai\b|cloud|data|analytics|datacom|catalyst|datamine|dragonfly|asknicely|couchdrop|google|microsoft|apple|meta|amazon|aws|netflix|atlassian|canva|nvidia|anthropic|openai|oracle|ibm|fujitsu|salesforce|sap\b|servicenow|palantir|snowflake|databricks|cyber)\b", "Tech & Software"),
]

# Canonical skill name -> case-insensitive regex pattern (compiled in strategy.py).
# Special boundaries prevent false positives on short names like "R", "Go", "C", "C#", "C++", ".NET".
SKILL_PATTERNS = {
    # Languages
    "Python": r"(?<![\w])python(?![\w])",
    "SQL": r"(?<![\w])(sql|t-sql|pl/sql|ansi\s+sql)(?![\w])",
    "R": r"(?<![\w\-/])R(?=\s*[,;:/)\]]|\s+(?:programming|language|studio|shiny|packages?|and|or|for|with|is)\b)",
    "Java": r"(?<![\w])java(?![\w\-])",
    "JavaScript": r"(?<![\w])(javascript|ecmascript|js)(?![\w])",
    "TypeScript": r"(?<![\w])typescript(?![\w])",
    "C#": r"(?<![\w])c#(?![\w])",
    "C++": r"(?<![\w])c\+\+(?![\w])",
    "Go": r"(?<![\w])golang(?![\w])|(?<![\w])Go(?=\s*[,;:/)\]]|\s+(?:programming|language|and|or|backend|services?|microservices?)\b)",
    "Rust": r"(?<![\w])rust(?![\w])",
    "Scala": r"(?<![\w])scala(?![\w])",
    "Kotlin": r"(?<![\w])kotlin(?![\w])",
    "Swift": r"(?<![\w])swift(?![\w])",
    "PHP": r"(?<![\w])php(?![\w])",
    "Ruby": r"(?<![\w])ruby(?![\w])",
    "Bash / Shell": r"(?<![\w])(bash|shell\s+script(?:ing)?|powershell)(?![\w])",
    "HTML/CSS": r"(?<![\w])(html5?|css3?)(?![\w])",
    "SAS": r"(?<![\w])SAS(?![\w])",
    "MATLAB": r"(?<![\w])matlab(?![\w])",
    "DAX": r"(?<![\w])DAX(?![\w])",
    "VBA": r"(?<![\w])vba(?![\w])",

    # Data, Analytics & BI
    "Excel": r"(?<![\w])(microsoft\s+excel|ms\s+excel|excel)(?![\w])",
    "Power BI": r"(?<![\w])(power\s*bi|powerbi)(?![\w])",
    "Tableau": r"(?<![\w])tableau(?![\w])",
    "Looker": r"(?<![\w])looker(?![\w])",
    "Qlik": r"(?<![\w])qlik(?:\s*sense|\s*view)?(?![\w])",
    "Pandas": r"(?<![\w])pandas(?![\w])",
    "NumPy": r"(?<![\w])numpy(?![\w])",
    "dbt": r"(?<![\w])dbt(?![\w])",
    "Airflow": r"(?<![\w])(apache\s+airflow|airflow)(?![\w])",
    "Apache Spark": r"(?<![\w])(pyspark|apache\s+spark|spark)(?![\w])",
    "Kafka": r"(?<![\w])(apache\s+kafka|kafka)(?![\w])",
    "Snowflake": r"(?<![\w])snowflake(?![\w])",
    "Databricks": r"(?<![\w])databricks(?![\w])",
    "BigQuery": r"(?<![\w])(bigquery|big\s+query)(?![\w])",
    "Redshift": r"(?<![\w])redshift(?![\w])",
    "Synapse": r"(?<![\w])(azure\s+synapse|synapse)(?![\w])",
    "Fabric": r"(?<![\w])(microsoft\s+fabric)(?![\w])",
    "ETL / ELT": r"(?<![\w])(etl|elt|data\s+pipelines?|data\s+warehous(?:e|ing))(?![\w])",
    "Statistics": r"(?<![\w])(statistics|statistical\s+(?:analysis|model(?:ling|ing))|a/b\s+testing|hypothesis\s+testing|econometrics)(?![\w])",
    "Data Visualisation": r"(?<![\w])(data\s+visuali[sz]ation|dashboard(?:s|ing)?)(?![\w])",
    "Data Modelling": r"(?<![\w])(data\s+model(?:ling|ing)|star\s+schema|dimensional\s+model(?:ling|ing))(?![\w])",

    # AI / Machine Learning
    "Machine Learning": r"(?<![\w])(machine\s+learning|\bml\b)(?![\w])",
    "Deep Learning": r"(?<![\w])(deep\s+learning|neural\s+networks?)(?![\w])",
    "PyTorch": r"(?<![\w])pytorch(?![\w])",
    "TensorFlow": r"(?<![\w])(tensorflow|keras)(?![\w])",
    "Scikit-learn": r"(?<![\w])(scikit[\s\-]?learn|sklearn)(?![\w])",
    "XGBoost": r"(?<![\w])(xgboost|lightgbm|catboost)(?![\w])",
    "NLP": r"(?<![\w])(nlp|natural\s+language\s+processing)(?![\w])",
    "Computer Vision": r"(?<![\w])(computer\s+vision|opencv|yolo|object\s+detection|image\s+(?:analysis|segmentation))(?![\w])",
    "LLMs / GenAI": r"(?<![\w])(llms?|large\s+language\s+models?|generative\s+ai|genai|gen\s+ai|langchain|rag\b|transformers?|hugging\s*face|openai)(?![\w])",
    "MLOps": r"(?<![\w])(mlops|mlflow|kubeflow|sagemaker|vertex\s+ai)(?![\w])",
    "Remote Sensing / GIS": r"(?<![\w])(gis|arcgis|qgis|geospatial|remote\s+sensing)(?![\w])",

    # Databases
    "PostgreSQL": r"(?<![\w])(postgresql|postgres)(?![\w])",
    "MySQL": r"(?<![\w])mysql(?![\w])",
    "SQL Server": r"(?<![\w])(sql\s+server|mssql|ssms|ssis|ssrs)(?![\w])",
    "Oracle": r"(?<![\w])oracle(?![\w])",
    "MongoDB": r"(?<![\w])mongodb(?![\w])",
    "Redis": r"(?<![\w])redis(?![\w])",
    "Elasticsearch": r"(?<![\w])(elasticsearch|opensearch)(?![\w])",
    "SQLite": r"(?<![\w])sqlite(?![\w])",

    # Cloud & DevOps
    "AWS": r"(?<![\w])(aws|amazon\s+web\s+services|ec2|s3|aws\s+lambda)(?![\w])",
    "Azure": r"(?<![\w])(azure|microsoft\s+azure)(?![\w])",
    "GCP": r"(?<![\w])(gcp|google\s+cloud)(?![\w])",
    "Docker": r"(?<![\w])docker(?![\w])",
    "Kubernetes": r"(?<![\w])(kubernetes|k8s)(?![\w])",
    "Terraform": r"(?<![\w])terraform(?![\w])",
    "CI/CD": r"(?<![\w])(ci\s*/\s*cd|github\s+actions|gitlab\s+ci|jenkins|azure\s+devops|buildkite)(?![\w])",
    "Linux": r"(?<![\w])(linux|ubuntu|unix)(?![\w])",
    "Git": r"(?<![\w])(git|github|gitlab|bitbucket)(?![\w])",
    "Serverless": r"(?<![\w])(serverless|cloud\s+functions|azure\s+functions)(?![\w])",

    # Software & Web Engineering
    "React": r"(?<![\w])(react(?:\.js|js)?|next\.js|nextjs)(?![\w])",
    "Angular": r"(?<![\w])angular(?![\w])",
    "Vue.js": r"(?<![\w])(vue\.js|vuejs|vue3?)(?![\w])",
    "Node.js": r"(?<![\w])(node\.js|nodejs|express\.js)(?![\w])",
    ".NET": r"(?<![\w])(\.net|dotnet|asp\.net)(?![\w])",
    "Django": r"(?<![\w])django(?![\w])",
    "Flask": r"(?<![\w])flask(?![\w])",
    "FastAPI": r"(?<![\w])fastapi(?![\w])",
    "Spring Boot": r"(?<![\w])spring\s+boot(?![\w])",
    "REST APIs": r"(?<![\w])(rest(?:ful)?\s*apis?|web\s*apis?|openapi|swagger)(?![\w])",
    "GraphQL": r"(?<![\w])graphql(?![\w])",
    "Microservices": r"(?<![\w])microservices?(?![\w])",
    "Testing / QA": r"(?<![\w])(pytest|junit|xunit|selenium|playwright|cypress|unit\s+test(?:ing|s)|test\s+automation)(?![\w])",

    # Security, Platform & Tools
    "Cybersecurity": r"(?<![\w])(cyber\s*security|siem|splunk|owasp|zero\s+trust|iso\s*27001|soc\s+2|penetration\s+testing)(?![\w])",
    "Jira / Confluence": r"(?<![\w])(jira|confluence)(?![\w])",
    "Agile / Scrum": r"(?<![\w])(agile|scrum|kanban)(?![\w])",
    "SAP": r"(?<![\w])SAP(?![\w])",
    "Salesforce": r"(?<![\w])salesforce(?![\w])",
    "Figma": r"(?<![\w])figma(?![\w])",
    "Stakeholder Management": r"(?<![\w])stakeholder\s+(?:management|engagement|communication)(?![\w])",
    "Communication": r"(?<![\w])(written\s+and\s+verbal\s+communication|communication\s+skills|storytelling|presenting\s+to)(?![\w])",
}

# Skills where exact casing matters to avoid matching normal English words (e.g. "r", "go", "sas", "sap").
CASE_SENSITIVE_SKILLS = {"R", "Go", "SAS", "SAP"}
