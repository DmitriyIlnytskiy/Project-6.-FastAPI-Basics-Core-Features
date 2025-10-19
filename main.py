from typing import Optional, List, Annotated
from fastapi import FastAPI, APIRouter, HTTPException, status, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Recipe API (beginner)")

# Static files and templates
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Part 1: Hello route
@app.get("/hello", summary="Hello route", description="Returns a simple Hello, world! message.")
def hello():
    return "Hello, world!"


# Domain: Recipe Parts 2–6
# In-memory "database"
_db: List[dict] = []
_next_id = 1


# Pydantic models
class RecipeCreate(BaseModel):

    title: str = Field(..., min_length=3, description="Recipe title (min 3 characters)")

    rating: float = Field(..., gt=0, le=5, description="Rating (0, 5)")

    description: Optional[str] = Field(None, max_length=300, description="Optionaal description")

    servings: int = Field(1, gt=0, description="Number of servings")

class RecipeUpdate(BaseModel):

    # This update model requires "title" - required field.
    title: str = Field(..., min_length=3, description="Updated title (required in this PUT)")

    description: Optional[str] = Field(None, max_length=300, description="Optional updated description")

    servings: Optional[int] = Field(None, gt=0, description="Optional updated servings")

    rating: Optional[float] = Field(None, gt=0, le=5, description="Optional updated rating")




class RecipeOut(BaseModel):

    id: int

    title: str

    rating: float

    description: Optional[str]

    servings: int

    archived: bool = False



# Part 2: Path and Query examples (also used in docs)
@app.get("/greet/{name}", summary="Greetings", description="Say hello")
def greet(name: str):
    return {"message": f"Hello, {name}!"}


@app.get("/square", summary="Square number", description="Return the square of an integer query parameter called 'number' ")
def square(number: int):
    return {"number": number, "square": number * number}



# Part 7: Dependency for token verification
VALID_TOKEN = "open-sesame"  # valid token

def verify_token(
    x_api_token: Annotated[Optional[str], Header(alias="X-API-Token")] = None,
    q_token: Annotated[Optional[str], Query(alias="token")] = None,
):
    """
    Dependency to verify token either by header X-API-Token or query ?token=
    Raises 401 if invalid or missing
    """
    token = x_api_token or q_token
    if token != VALID_TOKEN:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")
    return token



# Routers (Part 4)
recipes_router = APIRouter(prefix="/recipes", tags=["recipes"])

admin_router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(verify_token)])  # protected router


# Helper utils
def _get_recipe_by_id(recipe_id: int) -> Optional[dict]:
    for r in _db:
        if r["id"] == recipe_id:
            return r
    return None



# Part 3: POST and PUT with Pydantic validation
@recipes_router.post("", response_model=RecipeOut, status_code=status.HTTP_201_CREATED, summary="Create a recipe")
def create_recipe(payload: RecipeCreate):

    global _next_id

    new = payload.dict()

    new_obj = {

        "id": _next_id,

        "title": new["title"],

        "rating": new["rating"],
        "description": new.get("description"),
        "servings": new["servings"],

        "archived": False,
    }


    _db.append(new_obj)

    _next_id += 1

    return new_obj

@recipes_router.put("/{recipe_id}", response_model=RecipeOut, summary="Update a recipe")
def update_recipe(recipe_id: int, payload: RecipeUpdate):

    # Validate id
    if recipe_id < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ID")

    existing = _get_recipe_by_id(recipe_id)

    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")

    if existing["archived"]:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Recipe archived")

    # Update only provided fields (title required)
    data = payload.dict(exclude_unset=True)

    for k, v in data.items():
        existing[k] = v


    return existing



# Part 5: GET list, GET by id, DELETE (archive)
@recipes_router.get("", response_model=List[RecipeOut], summary="List active recipes")
def list_recipes():

    active = [r for r in _db if not r.get("archived", False)]
    # Optionally return 204 if no active recipes
    return active

@recipes_router.get("/{recipe_id}", response_model=RecipeOut, summary="Get a recipe by id")
def get_recipe(recipe_id: int):

    if recipe_id < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ID")
    r = _get_recipe_by_id(recipe_id)

    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    
    if r.get("archived", False):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Recipe archived")
    

    return r

@recipes_router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Archive (soft delete) a recipe")
def archive_recipe(recipe_id: int):

    if recipe_id < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ID")
    
    r = _get_recipe_by_id(recipe_id)

    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    
    if r.get("archived", False):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Already archived")
    
    r["archived"] = True


    return JSONResponse(status_code=status.HTTP_204_NO_CONTENT, content=None)



# Part 6: HTML templates for recipes
@recipes_router.get("/html", response_class=HTMLResponse, summary="Render recipes list (HTML)")
def recipes_list_html(request: Request):
    active = [r for r in _db if not r.get("archived", False)]

    return templates.TemplateResponse("list.html", {"request": request, "recipes": active})



@recipes_router.get("/{recipe_id}/html", response_class=HTMLResponse, summary="Render recipe detail (HTML)")
def recipe_detail_html(request: Request, recipe_id: int):

    r = _get_recipe_by_id(recipe_id)

    if not r or r.get("archived", False):
        # For simplicity, return 404 page
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found or archived")
    

    return templates.TemplateResponse("detail.html", {"request": request, "recipe": r})



# Admin router example (protected)
@admin_router.get("/secure-data", summary="Protected secure data endpoint")
def secure_data(token: Annotated[str, Depends(verify_token)]):

    # If we reached here, the token was valid
    return {"message": "Secure data access granted", "token_used": token}


# Register routers
app.include_router(recipes_router)
app.include_router(admin_router)


# Small startup seed so /recipes initially has something to show
@app.on_event("startup")
def startup_seed():
    global _db, _next_id
    if not _db:

        _db.append({
            "id": _next_id,
            "title": "Sample Pancakes",
            "rating": 4.5,
            "description": "Fluffy pancakes for testing",
            "servings": 2,
            "archived": False
        })

        _next_id += 1

        _db.append({
            "id": _next_id,
            "title": "Old Archived Salad",
            "rating": 3.0,
            "description": "An archived example",
            "servings": 1,
            "archived": True
        })
        
        _next_id += 1
