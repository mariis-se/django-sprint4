from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.constants import POSTS_PER_PAGE

from .forms import CommentForm, PostForm, UserEditForm
from .models import Category, Post, User


def publication_filter():
    return Q(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True,
    )


def get_posts(posts):
    return (
        posts
        .select_related('author', 'category', 'location')
        .annotate(comment_count=Count('comments'))
        .order_by('-pub_date')
    )


def visible_posts(user):
    condition = publication_filter()

    if user.is_authenticated:
        condition |= Q(author=user)

    return get_posts(Post.objects).filter(condition)


def paginate_posts(request, posts):
    paginator = Paginator(posts, POSTS_PER_PAGE)
    return paginator.get_page(request.GET.get('page'))


def index(request):
    posts = get_posts(Post.objects).filter(publication_filter())
    context = {
        'page_obj': paginate_posts(request, posts),
    }
    return render(request, 'blog/index.html', context)


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category,
        slug=category_slug,
        is_published=True,
    )
    posts = get_posts(category.posts).filter(publication_filter())
    context = {
        'category': category,
        'page_obj': paginate_posts(request, posts),
    }
    return render(request, 'blog/category.html', context)


def render_post_detail(request, post, form=None):
    if form is None:
        form = CommentForm()

    context = {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
    }
    return render(request, 'blog/detail.html', context)


def get_visible_post(user, post_id):
    message = f'Публикация с post_id={post_id} недоступна.'

    try:
        post = get_object_or_404(Post, pk=post_id)
    except Http404 as error:
        raise Http404(message) from error

    if post.author_id != user.pk and not Post.objects.filter(
        publication_filter(), pk=post_id,
    ).exists():
        raise Http404(message)

    return post


def post_detail(request, post_id):
    post = get_visible_post(request.user, post_id)
    return render_post_detail(request, post)


def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    posts = visible_posts(request.user).filter(
        author=profile_user,
    )
    context = {
        'profile': profile_user,
        'page_obj': paginate_posts(request, posts),
    }
    return render(request, 'blog/profile.html', context)


@login_required
def edit_profile(request):
    form = UserEditForm(
        request.POST if request.method == 'POST' else None,
        instance=request.user,
    )

    if form.is_valid():
        user = form.save()
        return redirect('blog:profile', username=user.username)

    return render(
        request,
        'blog/user.html',
        {'form': form},
    )


@login_required
def manage_post(request, post_id=None, delete=False):
    post = None

    if post_id is not None:
        post = get_object_or_404(Post, pk=post_id)

        if request.user != post.author:
            return redirect('blog:post_detail', post_id=post_id)

    is_post = request.method == 'POST'

    if delete and is_post:
        post.delete()
        return redirect('blog:profile', username=request.user.username)

    form = PostForm(
        request.POST if is_post else None,
        request.FILES if is_post else None,
        instance=post,
    )

    if not delete and form.is_valid():
        saved_post = form.save(commit=False)

        if post is None:
            saved_post.author = request.user

        saved_post.save()

        if post is None:
            return redirect('blog:profile', username=request.user.username)

        return redirect('blog:post_detail', post_id=saved_post.pk)

    return render(
        request,
        'blog/create.html',
        {'form': form},
    )


@login_required
@require_POST
def add_comment(request, post_id):
    post = get_visible_post(request.user, post_id)

    form = CommentForm(request.POST)

    if form.is_valid():
        comment = form.save(commit=False)
        comment.author = request.user
        comment.post = post
        comment.save()

        return redirect(
            'blog:post_detail',
            post_id=post_id,
        )

    return render_post_detail(request, post, form)


@login_required
def manage_comment(request, post_id, comment_id, delete=False):
    post = get_visible_post(request.user, post_id)
    comment = get_object_or_404(post.comments, pk=comment_id)

    if request.user != comment.author:
        return redirect('blog:post_detail', post_id=post_id)

    if delete:
        if request.method == 'POST':
            comment.delete()
            return redirect(
                'blog:post_detail',
                post_id=post_id,
            )

        return render(
            request,
            'blog/comment.html',
            {'comment': comment},
        )

    form = CommentForm(
        request.POST if request.method == 'POST' else None,
        instance=comment,
    )

    if form.is_valid():
        form.save()
        return redirect(
            'blog:post_detail',
            post_id=post_id,
        )

    context = {
        'form': form,
        'comment': comment,
    }
    return render(request, 'blog/comment.html', context)
