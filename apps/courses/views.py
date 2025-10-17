from django.db.models import Q, Avg, Sum
from django.utils.text import slugify
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticatedOrReadOnly, IsAuthenticated
from apps.courses.models import Course, Category, Instructor, Section, Lesson, Enrollment, CourseReview


class CourseListAPIView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get(self, request):
        courses = Course.objects.filter(status='published')

        category = request.GET.get('category')
        level = request.GET.get('level')
        instructor = request.GET.get('instructor')
        min_price = request.GET.get('min_price')
        max_price = request.GET.get('max_price')
        is_featured = request.GET.get('is_featured')
        language = request.GET.get('language')
        search = request.GET.get('search')
        ordering = request.GET.get('ordering')

        if category:
            courses = courses.filter(category_id=category)
        if level:
            courses = courses.filter(level=level)
        if instructor:
            courses = courses.filter(instructor_id=instructor)
        if min_price:
            courses = courses.filter(price__gte=min_price)
        if max_price:
            courses = courses.filter(price__lte=max_price)
        if is_featured == 'true':
            courses = courses.filter(is_featured=True)
        if language:
            courses = courses.filter(language__icontains=language)
        if search:
            courses = courses.filter(Q(title__icontains=search) | Q(description__icontains=search))
        if ordering:
            courses = courses.order_by(ordering)

        if not courses.exists():
            return Response({"detail": "No courses found"}, status=404)

        data = []
        for course in courses:
            total_lessons = Lesson.objects.filter(section__course=course).count()
            total_duration = Lesson.objects.filter(section__course=course).aggregate(
                total=Sum('duration_minutes')
            )['total'] or 0
            avg_rating = CourseReview.objects.filter(course=course).aggregate(
                avg=Avg('rating')
            )['avg'] or 0
            reviews_count = CourseReview.objects.filter(course=course).count()
            students_count = Enrollment.objects.filter(course=course).count()

            data.append({
                "id": course.id,
                "title": course.title,
                "price": float(course.price),
                "final_price": float(course.price * (1 - course.discount_percentage / 100)),
                "category": {
                    "id": course.category.id,
                    "name": course.category.name,
                    "slug": course.category.slug,
                    "icon": course.category.icon
                },
                "instructor": {
                    "id": course.instructor.id,
                    "user": {
                        "username": course.instructor.user.username,
                        "first_name": course.instructor.user.first_name,
                        "last_name": course.instructor.user.last_name,
                    },
                    "profile_image": course.instructor.profile_image,
                    "rating": float(course.instructor.rating)
                },
                "total_lessons": total_lessons,
                "total_duration": total_duration,
                "students_count": students_count,
                "average_rating": round(avg_rating, 1),
                "reviews_count": reviews_count
            })
        return Response(data, status=200)


class CourseCreateAPIView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def post(self, request):
        data = request.data

        title = data.get('title', '')
        description = data.get('description', '')
        price = float(data.get('price', 0))
        discount = int(data.get('discount_percentage', 0))
        duration = float(data.get('duration_hours', 0))
        level = data.get('level')
        language = data.get('language', '')
        instructor_id = data.get('instructor')
        category_id = data.get('category')

        if len(title) < 10:
            return Response({"error": "Title must be at least 10 characters"}, status=400)
        if len(description) < 50:
            return Response({"error": "Description must be at least 50 characters"}, status=400)
        if price <= 0:
            return Response({"error": "Price must be greater than 0"}, status=400)
        if not (0 <= discount <= 100):
            return Response({"error": "Discount must be between 0 and 100"}, status=400)
        if duration <= 0:
            return Response({"error": "Duration must be greater than 0"}, status=400)
        if level not in ['beginner', 'intermediate', 'advanced']:
            return Response({"error": "Invalid level"}, status=400)
        if not language:
            return Response({"error": "Language is required"}, status=400)

        try:
            instructor = Instructor.objects.get(id=instructor_id, is_verified=True)
        except Instructor.DoesNotExist:
            return Response({"error": "Instructor not found or not verified"}, status=400)

        try:
            category = Category.objects.get(id=category_id, is_active=True)
        except Category.DoesNotExist:
            return Response({"error": "Category not found or inactive"}, status=400)

        base_slug = slugify(title)
        slug = base_slug
        counter = 1
        while Course.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1

        course = Course.objects.create(
            title=title,
            description=description,
            instructor=instructor,
            category=category,
            price=price,
            discount_percentage=discount,
            level=level,
            duration_hours=duration,
            requirements=data.get('requirements'),
            what_you_learn=data.get('what_you_learn'),
            language=language,
            thumbnail=data.get('thumbnail'),
            slug=slug,
            status='draft'
        )

        response_data = {
            "id": course.id,
            "title": course.title,
            "slug": course.slug,
            "status": course.status
        }
        return Response(response_data, status=201)


class CourseDetailAPIView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get(self, request, pk):
        try:
            course = Course.objects.get(pk=pk)
            if course.status == 'archived':
                return Response({"detail": "Course not found"}, status=404)
        except Course.DoesNotExist:
            return Response({"detail": "Course not found"}, status=404)

        instructor = course.instructor
        category = course.category

        sections_data = []
        sections = Section.objects.filter(course=course)
        for section in sections:
            lessons = Lesson.objects.filter(section=section)
            lessons_data = [
                {
                    "id": lesson.id,
                    "title": lesson.title,
                    "duration_minutes": lesson.duration_minutes,
                    "order": lesson.order,
                    "is_preview": lesson.is_preview
                }
                for lesson in lessons
            ]
            sections_data.append({
                "id": section.id,
                "title": section.title,
                "description": section.description,
                "order": section.order,
                "lessons": lessons_data,
                "lessons_count": lessons.count(),
                "total_duration": lessons.aggregate(total=Sum('duration_minutes'))['total'] or 0
            })

        total_lessons = Lesson.objects.filter(section__course=course).count()
        total_duration = Lesson.objects.filter(section__course=course).aggregate(
            total=Sum('duration_minutes')
        )['total'] or 0

        reviews = CourseReview.objects.filter(course=course)
        reviews_data = [
            {
                "id": r.id,
                "student": {
                    "id": r.student.id,
                    "username": r.student.username,
                    "full_name": f"{r.student.first_name} {r.student.last_name}"
                },
                "rating": r.rating,
                "title": r.title,
                "comment": r.comment,
                "created_at": r.created_at
            }
            for r in reviews
        ]

        is_enrolled = False
        if request.user.is_authenticated:
            is_enrolled = Enrollment.objects.filter(course=course, student=request.user).exists()

        data = {
            "id": course.id,
            "title": course.title,
            "slug": course.slug,
            "description": course.description,
            "instructor": {
                "id": instructor.id,
                "user": {
                    "id": instructor.user.id,
                    "username": instructor.user.username,
                    "first_name": instructor.user.first_name,
                    "last_name": instructor.user.last_name,
                    "email": instructor.user.email,
                },
                "bio": instructor.bio,
                "profile_image": instructor.profile_image,
                "expertise": instructor.expertise,
                "total_students": Enrollment.objects.filter(course__instructor=instructor).count(),
                "rating": float(instructor.rating),
                "is_verified": instructor.is_verified,
                "courses_count": Course.objects.filter(instructor=instructor).count()
            },
            "category": {
                "id": category.id,
                "name": category.name,
                "slug": category.slug,
                "icon": category.icon,
                "parent": {
                    "id": category.parent.id,
                    "name": category.parent.name,
                } if category.parent else None
            },
            "thumbnail": course.thumbnail,
            "trailer_url": course.trailer_url,
            "price": str(course.price),
            "discount_percentage": course.discount_percentage,
            "final_price": str(course.price * (1 - course.discount_percentage / 100)),
            "level": course.level,
            "status": course.status,
            "duration_hours": str(course.duration_hours),
            "requirements": course.requirements,
            "what_you_learn": course.what_you_learn,
            "language": course.language,
            "is_featured": course.is_featured,
            "sections": sections_data,
            "total_sections": sections.count(),
            "total_lessons": total_lessons,
            "total_duration_minutes": total_duration,
            "students_count": Enrollment.objects.filter(course=course).count(),
            "reviews": reviews_data,
            "reviews_count": reviews.count(),
            "average_rating": round(reviews.aggregate(avg=Avg('rating'))['avg'] or 0, 1),
            "is_enrolled": is_enrolled,
            "created_at": course.created_at,
            "updated_at": course.updated_at
        }

        return Response(data, status=200)


class CourseUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        try:
            course = Course.objects.get(pk=pk)
        except Course.DoesNotExist:
            return Response({"detail": "Course not found"}, status=404)

        if course.instructor.user != request.user:
            return Response({"detail": "You do not have permission to update this course"}, status=403)

        data = request.data

        title = data.get('title', '')
        description = data.get('description', '')
        price = float(data.get('price', 0))
        discount = int(data.get('discount_percentage', 0))
        duration = float(data.get('duration_hours', 0))
        level = data.get('level')
        language = data.get('language', '')

        if len(title) < 10:
            return Response({"error": "Title must be at least 10 characters"}, status=400)
        if len(description) < 50:
            return Response({"error": "Description must be at least 50 characters"}, status=400)
        if price <= 0:
            return Response({"error": "Price must be greater than 0"}, status=400)
        if not (0 <= discount <= 100):
            return Response({"error": "Discount must be between 0 and 100"}, status=400)
        if duration <= 0:
            return Response({"error": "Duration must be greater than 0"}, status=400)
        if level not in ['beginner', 'intermediate', 'advanced']:
            return Response({"error": "Invalid level"}, status=400)
        if not language:
            return Response({"error": "Language is required"}, status=400)


        if title != course.title:
            base_slug = slugify(title)
            slug = base_slug
            counter = 1
            while Course.objects.filter(slug=slug).exclude(pk=pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            course.slug = slug

        course.title = title
        course.description = description
        course.price = price
        course.discount_percentage = discount
        course.duration_hours = duration
        course.level = level
        course.language = language
        course.requirements = data.get('requirements', course.requirements)
        course.what_you_learn = data.get('what_you_learn', course.what_you_learn)
        course.thumbnail = data.get('thumbnail', course.thumbnail)
        course.status = data.get('status', course.status)
        course.save()

        return Response({
            "id": course.id,
            "title": course.title,
            "slug": course.slug,
            "status": course.status
        }, status=200)

    def patch(self, request, pk):
        try:
            course = Course.objects.get(pk=pk)
        except Course.DoesNotExist:
            return Response({"detail": "Course not found"}, status=404)

        if course.instructor.user != request.user:
            return Response({"detail": "You do not have permission to update this course"}, status=403)

        data = request.data

        if 'title' in data:
            title = data['title']
            if len(title) < 10:
                return Response({"error": "Title must be at least 10 characters"}, status=400)
            course.title = title
            base_slug = slugify(title)
            slug = base_slug
            counter = 1
            while Course.objects.filter(slug=slug).exclude(pk=pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            course.slug = slug

        if 'description' in data:
            if len(data['description']) < 50:
                return Response({"error": "Description must be at least 50 characters"}, status=400)
            course.description = data['description']

        if 'price' in data:
            price = float(data['price'])
            if price <= 0:
                return Response({"error": "Price must be greater than 0"}, status=400)
            course.price = price

        if 'discount_percentage' in data:
            discount = int(data['discount_percentage'])
            if not (0 <= discount <= 100):
                return Response({"error": "Discount must be between 0 and 100"}, status=400)
            course.discount_percentage = discount

        if 'duration_hours' in data:
            duration = float(data['duration_hours'])
            if duration <= 0:
                return Response({"error": "Duration must be greater than 0"}, status=400)
            course.duration_hours = duration

        if 'level' in data:
            level = data['level']
            if level not in ['beginner', 'intermediate', 'advanced']:
                return Response({"error": "Invalid level"}, status=400)
            course.level = level

        if 'language' in data:
            if not data['language']:
                return Response({"error": "Language is required"}, status=400)
            course.language = data['language']

        if 'requirements' in data:
            course.requirements = data['requirements']
        if 'what_you_learn' in data:
            course.what_you_learn = data['what_you_learn']
        if 'thumbnail' in data:
            course.thumbnail = data['thumbnail']
        if 'status' in data:
            course.status = data['status']
        if 'is_featured' in data:
            course.is_featured = data['is_featured']

        course.save()

        return Response({
            "id": course.id,
            "title": course.title,
            "slug": course.slug,
            "status": course.status
        }, status=200)


class CourseDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        try:
            course = Course.objects.get(pk=pk)
        except Course.DoesNotExist:
            return Response({"detail": "Course not found"}, status=404)

        if course.instructor.user != request.user:
            return Response({"detail": "You do not have permission to delete this course"}, status=403)

        course.delete()
        return Response({"detail": "Course deleted successfully"}, status=200)